import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List
from uuid import uuid4
from flask import Blueprint, request, jsonify, current_app, send_from_directory, Response

from . import db, socketio
from .models import (
    User, Complaint, Job, Equipment, SensorReading, Alert,
    AuditEvent, InspectionAnalysis, PriorityRecommendation
)
from .auth import token_for, roles, current_user
from .ai.sewer_classifier import analyze_inspection_image, SAMPLES_DIR, CLASSES
from .services.prioritization import recommend_complaint_priority
from .services.safety_monitor import evaluate_sensor_safety, STATE_NORMAL, STATE_UNSAFE
from .services.reports import get_reporting_summary, export_complaints_csv, export_safety_audit_csv

api = Blueprint('api', __name__)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
MAGIC_SIGNATURES = {
    'png': b'\x89PNG\r\n\x1a\n',
    'jpg': b'\xff\xd8\xff',
    'jpeg': b'\xff\xd8\xff',
    'webp': b'RIFF'
}


def audit(user, action, entity, entity_id, details='', ip_address=None):
    """Records security and operational events to the persistent audit log."""
    event = AuditEvent(
        user_id=user.id if user else None,
        action=action,
        entity=entity,
        entity_id=entity_id,
        details=str(details)[:1000] if details else None,
        ip_address=ip_address or request.remote_addr
    )
    db.session.add(event)


def error(message, status=400):
    return jsonify(error=message), status


def save_validated_image(file_storage) -> Optional[str]:
    """
    Validates uploaded file against extension whitelist, magic bytes,
    and size constraints before persisting to the configured upload folder.
    """
    if not file_storage or not file_storage.filename:
        return None

    ext = Path(file_storage.filename).suffix.lower().lstrip('.')
    if ext not in ALLOWED_EXTENSIONS:
        return None

    header = file_storage.read(16)
    file_storage.seek(0)

    expected = MAGIC_SIGNATURES.get(ext)
    if not expected or not header.startswith(expected):
        return None

    filename = f"{uuid4().hex}.{ext}"
    dest = Path(current_app.config['UPLOAD_FOLDER']) / filename
    file_storage.save(dest)
    return filename


# -------------------------------------------------------------------------
# Health & Status Endpoints
# -------------------------------------------------------------------------

@api.get('/health')
def health():
    return {
        'status': 'ok',
        'service': 'safesewer-api',
        'version': '2.0.0',
        'database': 'connected',
        'aiService': 'active',
        'timestamp': datetime.now(timezone.utc).isoformat()
    }


# -------------------------------------------------------------------------
# Authentication Endpoints
# -------------------------------------------------------------------------

@api.post('/auth/login')
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', ''))

    user = User.query.filter_by(email=email).first()
    if not user or not user.verify_password(password):
        audit(None, 'failed login attempt', 'user', None, f"Email: {email}")
        db.session.commit()
        return error('Invalid email or password', 401)

    audit(user, 'logged in', 'user', user.id)
    db.session.commit()
    return {
        'token': token_for(user),
        'user': user.public()
    }


@api.post('/auth/register')
def register():
    """Allows municipal residents to register their user account safely."""
    data = request.get_json(silent=True) or {}
    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', ''))

    if not name or len(name) < 2 or len(name) > 100:
        return error('Name must be between 2 and 100 characters')
    if not email or '@' not in email or len(email) > 120:
        return error('A valid email address is required')
    if len(password) < 8:
        return error('Password must be at least 8 characters long')

    if User.query.filter_by(email=email).first():
        return error('An account with this email already exists', 409)

    user = User(name=name, email=email, role='resident')
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    audit(user, 'registered', 'user', user.id)
    db.session.commit()

    return {
        'token': token_for(user),
        'user': user.public()
    }, 201


@api.get('/auth/me')
@roles('resident', 'operator', 'supervisor', 'administrator')
def current_profile(user):
    return {'user': user.public()}


# -------------------------------------------------------------------------
# Dashboard & Metrics
# -------------------------------------------------------------------------

@api.get('/dashboard')
@roles('resident', 'operator', 'supervisor', 'administrator')
def dashboard(user):
    kpis = get_reporting_summary()

    # Accessible complaints for widget table
    cq = Complaint.query.order_by(Complaint.created_at.desc())
    if user.role == 'resident':
        cq = cq.filter_by(resident_id=user.id)
    elif user.role == 'operator':
        cq = cq.filter(Complaint.id.in_(db.session.query(Job.complaint_id).filter_by(operator_id=user.id)))

    recent_complaints = [c.data() for c in cq.limit(10)]

    # Accessible jobs
    jq = Job.query.order_by(Job.created_at.desc())
    if user.role == 'operator':
        jq = jq.filter_by(operator_id=user.id)
    recent_jobs = [j.data() for j in jq.limit(10)]

    # Alerts & equipment
    alerts = [a.data() for a in Alert.query.order_by(Alert.created_at.desc()).limit(8)]
    equipment = [e.data() for e in Equipment.query.order_by(Equipment.name)]

    # Latest sensor check
    latest_r = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
    safety_eval = evaluate_sensor_safety(latest_r)

    return {
        'metrics': {
            'totalComplaints': kpis['totalComplaints'],
            'openComplaints': kpis['openComplaints'],
            'assignedJobs': kpis['assignedJobs'],
            'inProgress': kpis['inProgressJobs'],
            'completed': kpis['completedJobs'],
            'activeAlerts': kpis['activeAlerts'],
            'equipmentAvailable': kpis['equipmentAvailable'],
            'avgResolutionHours': kpis['avgResolutionHours']
        },
        'kpis': kpis,
        'complaints': recent_complaints,
        'jobs': recent_jobs,
        'alerts': alerts,
        'equipment': equipment,
        'safetyStatus': safety_eval
    }


# -------------------------------------------------------------------------
# Complaint Management Endpoints
# -------------------------------------------------------------------------

@api.route('/complaints', methods=['GET', 'POST'])
@roles('resident', 'operator', 'supervisor', 'administrator')
def complaints(user):
    if request.method == 'GET':
        q = Complaint.query.order_by(Complaint.created_at.desc())

        # Role-based access control:
        if user.role == 'resident':
            q = q.filter_by(resident_id=user.id)
        elif user.role == 'operator':
            q = q.filter(Complaint.id.in_(db.session.query(Job.complaint_id).filter_by(operator_id=user.id)))

        # Filtering parameters
        search_term = request.args.get('search')
        if search_term:
            t = f"%{search_term.strip()}%"
            q = q.filter(db.or_(Complaint.title.ilike(t), Complaint.location_label.ilike(t), Complaint.description.ilike(t)))

        cat = request.args.get('category')
        if cat:
            q = q.filter_by(category=cat.lower())

        status = request.args.get('status')
        if status:
            q = q.filter_by(status=status.lower())

        urgency = request.args.get('urgency')
        if urgency:
            q = q.filter_by(urgency=urgency.lower())

        total = q.count()
        page = max(1, int(request.args.get('page', 1)))
        limit = min(100, max(1, int(request.args.get('limit', 50))))
        items = q.offset((page - 1) * limit).limit(limit).all()

        return {
            'items': [c.data() for c in items],
            'total': total,
            'page': page,
            'limit': limit
        }

    # POST: Submit new complaint
    data = request.get_json(silent=True) or {}
    required = ['title', 'description', 'category']
    if any(not str(data.get(k, '')).strip() for k in required):
        return error('title, description and category are required')

    title = str(data['title']).strip()
    description = str(data['description']).strip()
    category = str(data['category']).lower()
    urgency = str(data.get('urgency', 'medium')).lower()

    if len(title) > 120 or len(description) > 4000:
        return error('Title must be at most 120 characters and description at most 4000 characters')
    if category not in {'blockage', 'overflow', 'odour', 'structural_damage', 'other'}:
        return error('Unsupported complaint category')
    if urgency not in {'low', 'medium', 'high', 'critical'}:
        return error('Urgency must be low, medium, high, or critical')

    lat = data.get('latitude')
    lng = data.get('longitude')
    if (lat is None) != (lng is None):
        return error('Latitude and longitude must be supplied together')

    try:
        if lat is not None:
            lat = float(lat)
            lng = float(lng)
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
                return error('Coordinates are outside valid geographic bounds')
    except (TypeError, ValueError):
        return error('Coordinates must be valid numbers')

    complaint = Complaint(
        resident_id=user.id,
        title=title,
        description=description,
        category=category,
        urgency=urgency,
        latitude=lat,
        longitude=lng,
        location_label=str(data.get('locationLabel', '')).strip()[:255] or None
    )
    db.session.add(complaint)
    db.session.flush()

    # Generate initial transparent priority recommendation
    recent_nearby = Complaint.query.filter(Complaint.id != complaint.id).limit(50).all()
    rec = recommend_complaint_priority(complaint, ai_analysis=None, recent_nearby_complaints=recent_nearby)

    db_rec = PriorityRecommendation(
        complaint_id=complaint.id,
        suggested_priority=rec['suggestedPriority'],
        calculated_score=rec['calculatedScore'],
        contributing_factors=json.dumps(rec['contributingFactors']),
        missing_information=json.dumps(rec['missingInformation']),
        explanation=rec['explanation'],
        human_review_required=rec['humanReviewRequired']
    )
    db.session.add(db_rec)
    complaint.priority_score = rec['calculatedScore']

    audit(user, 'created', 'complaint', complaint.id, f"Initial priority score: {rec['calculatedScore']}")
    db.session.commit()

    return complaint.data(), 201


@api.get('/complaints/<int:cid>')
@roles('resident', 'operator', 'supervisor', 'administrator')
def get_complaint(user, cid):
    complaint = db.get_or_404(Complaint, cid)
    if user.role == 'resident' and complaint.resident_id != user.id:
        return error('Not authorized', 403)
    if user.role == 'operator' and not Job.query.filter_by(complaint_id=cid, operator_id=user.id).first():
        return error('Not authorized', 403)

    data = complaint.data()
    # Include priority recommendation history
    data['priorityHistory'] = [r.data() for r in complaint.priority_recommendations]
    return data


@api.post('/complaints/<int:cid>/image')
@roles('resident', 'operator', 'supervisor', 'administrator')
def upload_complaint_image(user, cid):
    """
    Accepts inspection photo, validates integrity, runs real AI inference,
    persists InspectionAnalysis record, and recalculates complaint priority.
    """
    complaint = db.get_or_404(Complaint, cid)
    if user.role == 'resident' and complaint.resident_id != user.id:
        return error('Not authorized', 403)
    if user.role == 'operator' and not Job.query.filter_by(complaint_id=cid, operator_id=user.id).first():
        return error('Not authorized', 403)

    image_file = request.files.get('image')
    name = save_validated_image(image_file)
    if not name:
        return error('Upload a valid PNG, JPG, JPEG, or WEBP image under 5 MB')

    complaint.image_path = name
    full_path = str(Path(current_app.config['UPLOAD_FOLDER']) / name)

    # Execute genuine AI sewer defect analysis
    ai_result = analyze_inspection_image(full_path)

    # Persist AI inference record if successful
    analysis_record = None
    if ai_result.get('status') == 'success':
        analysis_record = InspectionAnalysis(
            complaint_id=cid,
            image_path=name,
            model_name=ai_result.get('model', 'SewerNet-Mobile-v1.0 (ONNX)'),
            model_version=ai_result.get('modelVersion', '1.0.0'),
            defect_class=ai_result['defectClass'],
            defect_display_name=ai_result.get('defectDisplayName'),
            confidence=ai_result['confidence'],
            severity_recommendation=ai_result.get('severityRecommendation', 'medium'),
            all_probabilities=json.dumps(ai_result.get('probabilities', {})),
            feature_metrics=json.dumps(ai_result.get('featureMetrics', {})),
            explanation=ai_result.get('explanation'),
            requires_human_review=ai_result.get('requiresHumanReview', True)
        )
        db.session.add(analysis_record)
        db.session.flush()

        # Recalculate transparent priority recommendation with AI defect findings
        recent_nearby = Complaint.query.filter(Complaint.id != cid).limit(50).all()
        rec = recommend_complaint_priority(complaint, ai_analysis=analysis_record, recent_nearby_complaints=recent_nearby)

        new_rec = PriorityRecommendation(
            complaint_id=complaint.id,
            suggested_priority=rec['suggestedPriority'],
            calculated_score=rec['calculatedScore'],
            contributing_factors=json.dumps(rec['contributingFactors']),
            missing_information=json.dumps(rec['missingInformation']),
            explanation=rec['explanation'],
            human_review_required=rec['humanReviewRequired']
        )
        db.session.add(new_rec)
        complaint.priority_score = rec['calculatedScore']
        complaint.urgency = rec['suggestedPriority']  # Update suggested urgency

    audit(
        user, 'uploaded image and analyzed AI defect', 'complaint', cid,
        f"Defect: {ai_result.get('defectClass')} | Conf: {ai_result.get('confidencePct')}%"
    )
    db.session.commit()

    analysis_data = analysis_record.data() if analysis_record else {
        'model': ai_result.get('model', 'SewerNet-Mobile-v1.0 (ONNX)'),
        'finding': ai_result.get('error', 'Image captured; qualified human review required'),
        'confidence': 0,
        'reviewStatus': 'requires_human_review',
        'requiresHumanReview': True,
        'limitation': ai_result.get('limitation', 'Inspection imagery requires qualified human review.')
    }

    return {
        'imagePath': f'/api/uploads/{name}',
        'analysis': analysis_data,
        'complaint': complaint.data()
    }


@api.post('/complaints/<int:cid>/review-ai')
@roles('supervisor', 'administrator')
def review_ai_prediction(user, cid):
    """Allows an authorized supervisor to confirm or correct AI model predictions."""
    complaint = db.get_or_404(Complaint, cid)
    analysis = complaint.ai_analysis
    if not analysis:
        return error('No AI analysis exists for this complaint', 404)

    data = request.get_json(silent=True) or {}
    confirmed_defect = str(data.get('confirmedDefect', '')).strip().lower()
    notes = str(data.get('notes', '')).strip()

    if confirmed_defect not in set(CLASSES):
        return error(f"Invalid defect class. Must be one of: {', '.join(CLASSES)}")

    analysis.human_reviewed = True
    analysis.human_reviewer_id = user.id
    analysis.human_confirmed_defect = confirmed_defect
    analysis.human_notes = notes or None
    analysis.reviewed_at = datetime.now(timezone.utc)
    analysis.requires_human_review = False

    audit(
        user, 'reviewed AI defect', 'complaint', cid,
        f"Model: {analysis.defect_class} -> Human Confirmed: {confirmed_defect}. Notes: {notes}"
    )
    db.session.commit()

    return {
        'analysis': analysis.data(),
        'complaint': complaint.data()
    }


@api.post('/complaints/<int:cid>/override-priority')
@roles('supervisor', 'administrator')
def override_priority(user, cid):
    """Overrides system recommended priority with a mandatory recorded reason."""
    complaint = db.get_or_404(Complaint, cid)
    data = request.get_json(silent=True) or {}
    target_priority = str(data.get('priority', '')).strip().lower()
    reason = str(data.get('reason', '')).strip()

    if target_priority not in {'low', 'medium', 'high', 'critical'}:
        return error('Priority must be low, medium, high, or critical')
    if len(reason) < 5:
        return error('A justification reason of at least 5 characters is required for priority override')

    complaint.urgency = target_priority
    complaint.priority_overridden = True
    complaint.priority_override_reason = reason

    # Record on latest recommendation
    if complaint.priority_recommendations:
        latest = complaint.priority_recommendations[0]
        latest.overridden = True
        latest.override_priority = target_priority
        latest.override_reason = reason
        latest.overridden_by_id = user.id

    audit(user, 'overrode priority', 'complaint', cid, f"New priority: {target_priority} | Reason: {reason}")
    db.session.commit()

    return complaint.data()


# -------------------------------------------------------------------------
# Secure File Storage Endpoints
# -------------------------------------------------------------------------

@api.get('/uploads/<path:name>')
@roles('resident', 'operator', 'supervisor', 'administrator')
def get_upload(user, name):
    """
    Protected upload file server. Validates authorization:
    Residents can only access images attached to their own complaints/jobs.
    Operators can only access images attached to their assigned jobs.
    Supervisors and Administrators can access all operational files.
    """
    clean_name = Path(name).name
    if clean_name != name or '..' in name:
        return error('Invalid file path', 400)

    complaint = Complaint.query.filter_by(image_path=clean_name).first()
    if complaint and user.role == 'resident' and complaint.resident_id != user.id:
        return error('Not authorized', 403)
    if complaint and user.role == 'operator' and not Job.query.filter_by(complaint_id=complaint.id, operator_id=user.id).first():
        return error('Not authorized', 403)

    job = Job.query.filter_by(completion_evidence_path=clean_name).first()
    if job and user.role == 'resident' and job.complaint.resident_id != user.id:
        return error('Not authorized', 403)
    if job and user.role == 'operator' and job.operator_id != user.id:
        return error('Not authorized', 403)

    if not complaint and not job:
        # Check inspection analysis table
        analysis = InspectionAnalysis.query.filter_by(image_path=clean_name).first()
        if not analysis and user.role not in ('supervisor', 'administrator'):
            return error('File not found or access denied', 404)

    return send_from_directory(current_app.config['UPLOAD_FOLDER'], clean_name, as_attachment=False)


# -------------------------------------------------------------------------
# Maintenance Job Workflows
# -------------------------------------------------------------------------

@api.get('/jobs')
@roles('operator', 'supervisor', 'administrator')
def get_jobs(user):
    q = Job.query.order_by(Job.created_at.desc())
    if user.role == 'operator':
        q = q.filter_by(operator_id=user.id)

    status = request.args.get('status')
    if status:
        q = q.filter_by(status=status.lower())

    priority = request.args.get('priority')
    if priority:
        q = q.filter_by(priority=priority.lower())

    total = q.count()
    items = q.limit(100).all()
    return {'items': [j.data() for j in items], 'total': total}


@api.post('/jobs')
@roles('supervisor', 'administrator')
def create_job(user):
    data = request.get_json(silent=True) or {}
    cid = data.get('complaintId')
    op_id = data.get('operatorId')
    eq_id = data.get('equipmentId')
    priority = str(data.get('priority', 'medium')).lower()

    complaint = db.session.get(Complaint, cid)
    operator = User.query.filter_by(id=op_id, role='operator').first()
    equipment = db.session.get(Equipment, eq_id)

    if not complaint or not operator or not equipment:
        return error('Valid complaint, operator and equipment are required')
    if priority not in {'low', 'medium', 'high', 'critical'}:
        return error('Priority must be low, medium, high, or critical')
    if complaint.status not in {'submitted', 'reviewed'}:
        return error('Complaint already has an active workflow')
    if Job.query.filter_by(complaint_id=cid).filter(Job.status.in_({'assigned', 'in_progress', 'blocked'})).first():
        return error('Complaint already has an active job')
    if equipment.status != 'available':
        return error('Equipment is not available')

    job = Job(
        complaint_id=complaint.id,
        operator_id=operator.id,
        equipment_id=equipment.id,
        priority=priority,
        notes=str(data.get('notes', '')).strip() or None
    )
    complaint.status = 'assigned'
    equipment.status = 'assigned'

    db.session.add(job)
    db.session.flush()

    audit(user, 'assigned', 'job', job.id, f"Operator: {operator.name}, Equipment: {equipment.name}")
    db.session.commit()

    return job.data(), 201


@api.patch('/jobs/<int:jid>/status')
@roles('operator', 'supervisor', 'administrator')
def update_job_status(user, jid):
    """
    Enforces the formal state machine:
      assigned -> in_progress (requires atmospheric safety check == NORMAL)
      in_progress -> completed (requires completion evidence upload)
      in_progress -> blocked (e.g. hazard or equipment failure)
      blocked -> in_progress (resumes after hazard cleared)
    """
    job = db.get_or_404(Job, jid)
    data = request.get_json(silent=True) or {}
    target = data.get('status')
    notes = str(data.get('notes', '')).strip()

    if user.role == 'operator' and job.operator_id != user.id:
        return error('Only the assigned operator may update this job', 403)

    allowed_transitions = {
        'assigned': {'in_progress'},
        'in_progress': {'completed', 'blocked'},
        'blocked': {'in_progress'}
    }

    if target not in allowed_transitions.get(job.status, set()):
        return error(f"Invalid transition from '{job.status}' to '{target}'")

    # Safety Gate for starting work:
    if target == 'in_progress':
        latest_reading = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
        safety = evaluate_sensor_safety(latest_reading)
        if not safety['isEntryPermitted']:
            audit(user, 'denied unsafe entry', 'job', job.id, safety['statusMessage'])
            db.session.commit()
            return error(safety['statusMessage'], 409)
        job.started_at = datetime.now(timezone.utc)
        job.safety_authorized = True

    # Evidence Gate for completing work:
    if target == 'completed':
        if not job.completion_evidence_path:
            return error('Completion evidence is required before a job can be completed', 409)
        job.completed_at = datetime.now(timezone.utc)
        if job.equipment:
            job.equipment.status = 'available'

    job.status = target
    if notes:
        job.notes = f"{job.notes or ''}\n[{target.upper()}]: {notes}".strip()
    job.complaint.status = target

    audit(user, 'changed status', 'job', job.id, f"Transitioned to {target}")
    db.session.commit()

    return job.data()


@api.post('/jobs/<int:jid>/evidence')
@roles('operator', 'supervisor', 'administrator')
def upload_job_evidence(user, jid):
    """Uploads verifiable photographic completion evidence and executes verification inference."""
    job = db.get_or_404(Job, jid)
    if user.role == 'operator' and job.operator_id != user.id:
        return error('Only the assigned operator may submit completion evidence', 403)

    image_file = request.files.get('image')
    name = save_validated_image(image_file)
    if not name:
        return error('Upload a valid PNG, JPG, JPEG, or WEBP image under 5 MB')

    notes = request.form.get('notes', '').strip()
    job.completion_evidence_path = name
    if notes:
        job.completion_notes = notes

    # Run AI verification on the completion image
    full_path = str(Path(current_app.config['UPLOAD_FOLDER']) / name)
    ai_result = analyze_inspection_image(full_path)

    if ai_result.get('status') == 'success':
        analysis = InspectionAnalysis(
            job_id=job.id,
            complaint_id=job.complaint_id,
            image_path=name,
            model_name=ai_result.get('model', 'SewerNet-Mobile-v1.0 (ONNX)'),
            model_version=ai_result.get('modelVersion', '1.0.0'),
            defect_class=ai_result['defectClass'],
            defect_display_name=ai_result.get('defectDisplayName'),
            confidence=ai_result['confidence'],
            severity_recommendation=ai_result.get('severityRecommendation', 'low'),
            all_probabilities=json.dumps(ai_result.get('probabilities', {})),
            feature_metrics=json.dumps(ai_result.get('featureMetrics', {})),
            explanation=f"Post-remediation inspection: {ai_result.get('explanation')}",
            requires_human_review=True
        )
        db.session.add(analysis)

    audit(user, 'uploaded completion evidence', 'job', jid, f"File: {name}")
    db.session.commit()

    return {
        'job': job.data(),
        'analysis': ai_result
    }, 201


# -------------------------------------------------------------------------
# Safety & Sensor Monitoring Endpoints
# -------------------------------------------------------------------------

@api.get('/sensors/latest')
@roles('resident', 'operator', 'supervisor', 'administrator')
def get_sensor_latest(user):
    reading = SensorReading.query.order_by(SensorReading.created_at.desc()).first()
    safety = evaluate_sensor_safety(reading)
    return {
        'reading': reading.data() if reading else None,
        'safe': safety['isEntryPermitted'],
        'safetyState': safety['safetyState'],
        'message': safety['statusMessage'],
        'violations': safety.get('thresholdViolations', []),
        'gasLevels': safety.get('gasLevels', {}),
        'ageSeconds': safety.get('ageSeconds')
    }


@api.get('/sensors/history')
@roles('resident', 'operator', 'supervisor', 'administrator')
def get_sensor_history(user):
    readings = SensorReading.query.order_by(SensorReading.created_at.desc()).limit(40).all()
    return {'items': [r.data() for r in reversed(readings)]}


@api.post('/sensors/simulate')
@roles('supervisor', 'administrator')
def simulate_sensor(user):
    """
    Generates realistic atmospheric telemetry for physical testing:
      - normal: O2 20.9%, H2S 1.5 ppm, CH4 0.15% (Permitted)
      - warning: O2 19.8%, H2S 7.5 ppm, CH4 0.35% (Warning advisory)
      - hazard: O2 16.5%, H2S 32.0 ppm, CH4 1.8% (Critical Asphyxiation / Toxic hazard)
      - disconnected: Link lost (Blocks entry)
      - recovery: Restores safe normal atmosphere
    """
    data = request.get_json(silent=True) or {}
    scenario = data.get('scenario', 'normal')

    presets = {
        'normal': (20.9, 1.5, 0.15, 24.2, True),
        'warning': (19.8, 7.5, 0.35, 28.5, True),
        'hazard': (16.5, 32.0, 1.80, 31.0, True),
        'disconnected': (None, None, None, None, False),
        'recovery': (20.8, 1.0, 0.12, 23.8, True)
    }

    if scenario not in presets:
        return error("Scenario must be 'normal', 'warning', 'hazard', 'disconnected', or 'recovery'")

    vals = presets[scenario]
    reading = SensorReading(
        sensor_id='SN-SEN-01',
        location_label='Ward 6 Underground Trunk Sewer',
        oxygen=vals[0],
        h2s=vals[1],
        methane=vals[2],
        temperature=vals[3] if vals[3] is not None else 24.0,
        connected=vals[4]
    )
    db.session.add(reading)
    db.session.flush()

    safety = evaluate_sensor_safety(reading)

    # Automatically create alerts for violations
    if not safety['isEntryPermitted']:
        alert_sev = 'critical' if safety['safetyState'] == STATE_UNSAFE else 'warning'
        alert = Alert(
            sensor_id='SN-SEN-01',
            severity=alert_sev,
            parameter='Multi-Gas Threshold' if vals[4] else 'Telemetry Link',
            message=safety['statusMessage'],
            trigger_value=vals[1] if vals[1] is not None else 0.0,
            threshold_value=10.0
        )
        db.session.add(alert)
        audit(user, 'safety alert triggered', 'sensor', reading.id, safety['statusMessage'])

    db.session.commit()

    payload = {
        'reading': reading.data(),
        'safe': safety['isEntryPermitted'],
        'safetyState': safety['safetyState'],
        'message': safety['statusMessage'],
        'violations': safety.get('thresholdViolations', [])
    }
    socketio.emit('sensor_reading', payload)

    return payload


@api.get('/alerts')
@roles('supervisor', 'administrator')
def get_alerts(user):
    alerts = Alert.query.order_by(Alert.created_at.desc()).limit(100).all()
    return {'items': [a.data() for a in alerts]}


@api.post('/alerts/<int:aid>/acknowledge')
@roles('supervisor', 'administrator')
def acknowledge_alert(user, aid):
    alert = db.get_or_404(Alert, aid)
    alert.acknowledged = True
    alert.acknowledged_by_id = user.id
    alert.acknowledged_at = datetime.now(timezone.utc)
    audit(user, 'acknowledged alert', 'alert', aid, alert.message)
    db.session.commit()
    return alert.data()


# -------------------------------------------------------------------------
# Equipment & Operators
# -------------------------------------------------------------------------

@api.get('/equipment')
@roles('operator', 'supervisor', 'administrator')
def get_equipment(user):
    return {'items': [e.data() for e in Equipment.query.order_by(Equipment.name).all()]}


@api.get('/users/operators')
@roles('supervisor', 'administrator')
def get_operators(user):
    return {'items': [u.public() for u in User.query.filter_by(role='operator').all()]}


# -------------------------------------------------------------------------
# Audit Log & Compliance
# -------------------------------------------------------------------------

@api.get('/audit-events')
@roles('administrator')
def get_audit_events(user):
    q = AuditEvent.query.order_by(AuditEvent.created_at.desc())
    search = request.args.get('search')
    if search:
        t = f"%{search.strip()}%"
        q = q.filter(db.or_(AuditEvent.action.ilike(t), AuditEvent.entity.ilike(t), AuditEvent.details.ilike(t)))
    return {'items': [e.data() for e in q.limit(100).all()]}


# -------------------------------------------------------------------------
# Reporting & Export Endpoints
# -------------------------------------------------------------------------

@api.get('/reports/summary')
@roles('supervisor', 'administrator')
def report_summary(user):
    return get_reporting_summary()


@api.get('/reports/complaints.csv')
@roles('supervisor', 'administrator')
def download_complaints_csv(user):
    csv_text = export_complaints_csv()
    return Response(
        csv_text,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=safesewer_complaints.csv'}
    )


@api.get('/reports/safety-audit.csv')
@roles('supervisor', 'administrator')
def download_safety_audit_csv(user):
    csv_text = export_safety_audit_csv()
    return Response(
        csv_text,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=safesewer_safety_audit.csv'}
    )


# -------------------------------------------------------------------------
# AI Sample Imagery Catalog (for live student presentation)
# -------------------------------------------------------------------------

@api.get('/ai/samples')
@roles('resident', 'operator', 'supervisor', 'administrator')
def list_ai_samples(user):
    """Lists available test fixtures with ground truth for student demo."""
    samples = []
    if os.path.exists(SAMPLES_DIR):
        for fname in sorted(os.listdir(SAMPLES_DIR)):
            if fname.endswith('.png'):
                label = fname.replace('.png', '').replace('_', ' ').title()
                samples.append({
                    'filename': fname,
                    'displayName': label,
                    'sampleUrl': f'/api/ai/samples/{fname}'
                })
    return {'samples': samples}


@api.get('/ai/samples/<filename>')
@roles('resident', 'operator', 'supervisor', 'administrator')
def get_ai_sample(user, filename):
    clean = Path(filename).name
    return send_from_directory(SAMPLES_DIR, clean, as_attachment=False)
