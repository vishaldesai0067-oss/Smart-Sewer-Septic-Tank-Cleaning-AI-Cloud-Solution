import json
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from . import db


def now():
    return datetime.now(timezone.utc)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # resident, operator, supervisor, administrator
    created_at = db.Column(db.DateTime, default=now)

    def set_password(self, value):
        self.password_hash = generate_password_hash(value, method='pbkdf2:sha256:600000')

    def verify_password(self, value):
        return check_password_hash(self.password_hash, value)

    def public(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'role': self.role,
            'createdAt': self.created_at.isoformat() if self.created_at else None
        }


class Complaint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    resident_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(40), nullable=False)  # blockage, overflow, odour, structural_damage, other
    urgency = db.Column(db.String(15), default='medium')  # low, medium, high, critical
    status = db.Column(db.String(25), default='submitted')  # submitted, reviewed, assigned, in_progress, completed, rejected
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    location_label = db.Column(db.String(255))
    image_path = db.Column(db.String(255))
    priority_score = db.Column(db.Float)
    priority_overridden = db.Column(db.Boolean, default=False)
    priority_override_reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now)

    resident = db.relationship('User', foreign_keys=[resident_id])
    ai_analysis = db.relationship('InspectionAnalysis', backref='complaint', uselist=False, cascade='all, delete-orphan')
    priority_recommendations = db.relationship('PriorityRecommendation', backref='complaint', order_by='desc(PriorityRecommendation.created_at)', cascade='all, delete-orphan')

    def data(self):
        latest_rec = self.priority_recommendations[0] if self.priority_recommendations else None
        return {
            'id': self.id,
            'reference': f"SS-{self.id:05d}",
            'title': self.title,
            'description': self.description,
            'category': self.category,
            'urgency': self.urgency,
            'status': self.status,
            'location': {
                'lat': self.latitude,
                'lng': self.longitude,
                'label': self.location_label
            },
            'imagePath': f'/api/uploads/{self.image_path}' if self.image_path else None,
            'hasImage': bool(self.image_path),
            'priorityScore': self.priority_score,
            'priorityOverridden': bool(self.priority_overridden),
            'priorityOverrideReason': self.priority_override_reason,
            'aiAnalysis': self.ai_analysis.data() if self.ai_analysis else None,
            'priorityRecommendation': latest_rec.data() if latest_rec else None,
            'createdAt': self.created_at.isoformat() if self.created_at else None,
            'updatedAt': self.updated_at.isoformat() if self.updated_at else None,
            'resident': self.resident.public() if self.resident else None
        }


class InspectionAnalysis(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=True)
    job_id = db.Column(db.Integer, db.ForeignKey('job.id'), nullable=True)
    image_path = db.Column(db.String(255), nullable=False)
    model_name = db.Column(db.String(100), default='SewerNet-Mobile-v1.0 (ONNX)')
    model_version = db.Column(db.String(30), default='1.0.0')
    defect_class = db.Column(db.String(50), nullable=False)
    defect_display_name = db.Column(db.String(100))
    confidence = db.Column(db.Float, nullable=False)
    severity_recommendation = db.Column(db.String(20), default='medium')
    all_probabilities = db.Column(db.Text)  # JSON
    feature_metrics = db.Column(db.Text)    # JSON
    explanation = db.Column(db.Text)
    requires_human_review = db.Column(db.Boolean, default=True)
    human_reviewed = db.Column(db.Boolean, default=False)
    human_reviewer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    human_confirmed_defect = db.Column(db.String(50))
    human_notes = db.Column(db.Text)
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now)

    reviewer = db.relationship('User', foreign_keys=[human_reviewer_id])

    def data(self):
        probs = {}
        try:
            if self.all_probabilities:
                probs = json.loads(self.all_probabilities)
        except Exception:
            probs = {}

        metrics = {}
        try:
            if self.feature_metrics:
                metrics = json.loads(self.feature_metrics)
        except Exception:
            metrics = {}

        return {
            'id': self.id,
            'complaintId': self.complaint_id,
            'jobId': self.job_id,
            'imagePath': f'/api/uploads/{self.image_path}' if self.image_path else None,
            'modelName': self.model_name,
            'modelVersion': self.model_version,
            'defectClass': self.defect_class,
            'defectDisplayName': self.defect_display_name or self.defect_class.replace('_', ' ').title(),
            'confidence': round(self.confidence, 4) if self.confidence is not None else 0.0,
            'confidencePct': round(self.confidence * 100.0, 1) if self.confidence is not None else 0.0,
            'severityRecommendation': self.severity_recommendation,
            'probabilities': probs,
            'featureMetrics': metrics,
            'explanation': self.explanation,
            'requiresHumanReview': self.requires_human_review,
            'reviewStatus': 'requires_human_review' if self.requires_human_review else 'verified',
            'humanReviewed': self.human_reviewed,
            'humanReviewer': self.reviewer.public() if self.reviewer else None,
            'humanConfirmedDefect': self.human_confirmed_defect,
            'humanNotes': self.human_notes,
            'reviewedAt': self.reviewed_at.isoformat() if self.reviewed_at else None,
            'createdAt': self.created_at.isoformat() if self.created_at else None,
            'limitation': (
                'Operational prototype defect classifier. All detections should be verified by '
                'a certified sewer inspection technician prior to physical intervention.'
            )
        }


class PriorityRecommendation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=False)
    suggested_priority = db.Column(db.String(20), nullable=False)
    calculated_score = db.Column(db.Integer, nullable=False)
    contributing_factors = db.Column(db.Text)  # JSON
    missing_information = db.Column(db.Text)   # JSON
    explanation = db.Column(db.Text)
    human_review_required = db.Column(db.Boolean, default=False)
    overridden = db.Column(db.Boolean, default=False)
    override_priority = db.Column(db.String(20))
    override_reason = db.Column(db.Text)
    overridden_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=now)

    overridden_by = db.relationship('User', foreign_keys=[overridden_by_id])

    def data(self):
        factors = []
        try:
            if self.contributing_factors:
                factors = json.loads(self.contributing_factors)
        except Exception:
            factors = []

        missing = []
        try:
            if self.missing_information:
                missing = json.loads(self.missing_information)
        except Exception:
            missing = []

        return {
            'id': self.id,
            'complaintId': self.complaint_id,
            'suggestedPriority': self.suggested_priority,
            'calculatedScore': self.calculated_score,
            'contributingFactors': factors,
            'missingInformation': missing,
            'explanation': self.explanation,
            'humanReviewRequired': self.human_review_required,
            'overridden': self.overridden,
            'overridePriority': self.override_priority,
            'overrideReason': self.override_reason,
            'overriddenBy': self.overridden_by.public() if self.overridden_by else None,
            'effectivePriority': self.override_priority if self.overridden and self.override_priority else self.suggested_priority,
            'createdAt': self.created_at.isoformat() if self.created_at else None
        }


class Equipment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(60), nullable=False)  # vacuum_truck, gas_monitor, jetting_machine, cctv_crawler, safety_harness
    status = db.Column(db.String(20), default='available')  # available, assigned, maintenance, out_of_order
    last_inspection = db.Column(db.DateTime, default=now)
    fault = db.Column(db.Text)

    def data(self):
        return {
            'id': self.id,
            'name': self.name,
            'type': self.type,
            'status': self.status,
            'lastInspection': self.last_inspection.isoformat() if self.last_inspection else None,
            'fault': self.fault
        }


class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'))
    status = db.Column(db.String(25), default='assigned')  # assigned, in_progress, completed, blocked, cancelled
    priority = db.Column(db.String(15), default='medium')
    notes = db.Column(db.Text)
    completion_evidence_path = db.Column(db.String(255))
    completion_notes = db.Column(db.Text)
    safety_authorized = db.Column(db.Boolean, default=False)
    safety_checklist = db.Column(db.Text)  # JSON checklist of required precautions
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now)

    complaint = db.relationship('Complaint')
    operator = db.relationship('User', foreign_keys=[operator_id])
    equipment = db.relationship('Equipment')
    ai_analyses = db.relationship('InspectionAnalysis', backref='job', cascade='all, delete-orphan')

    def data(self):
        checklist = {}
        try:
            if self.safety_checklist:
                checklist = json.loads(self.safety_checklist)
        except Exception:
            checklist = {}

        return {
            'id': self.id,
            'reference': f"JOB-{self.id:04d}",
            'complaint': self.complaint.data() if self.complaint else None,
            'operator': self.operator.public() if self.operator else None,
            'equipment': self.equipment.data() if self.equipment else None,
            'status': self.status,
            'priority': self.priority,
            'notes': self.notes,
            'completionEvidencePath': f'/api/uploads/{self.completion_evidence_path}' if self.completion_evidence_path else None,
            'completionNotes': self.completion_notes,
            'safetyAuthorized': self.safety_authorized,
            'safetyChecklist': checklist,
            'startedAt': self.started_at.isoformat() if self.started_at else None,
            'completedAt': self.completed_at.isoformat() if self.completed_at else None,
            'createdAt': self.created_at.isoformat() if self.created_at else None,
            'updatedAt': self.updated_at.isoformat() if self.updated_at else None
        }


class SensorReading(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sensor_id = db.Column(db.String(50), default='SN-SEN-01')
    location_label = db.Column(db.String(255))
    job_id = db.Column(db.Integer, db.ForeignKey('job.id'), nullable=True)
    oxygen = db.Column(db.Float)
    h2s = db.Column(db.Float)
    methane = db.Column(db.Float)
    temperature = db.Column(db.Float, default=24.5)
    battery_pct = db.Column(db.Float, default=95.0)
    connected = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=now)

    def data(self):
        return {
            'id': self.id,
            'sensorId': self.sensor_id or 'SN-SEN-01',
            'locationLabel': self.location_label,
            'jobId': self.job_id,
            'oxygen': self.oxygen,
            'h2s': self.h2s,
            'methane': self.methane,
            'temperature': self.temperature,
            'batteryPct': self.battery_pct,
            'connected': self.connected,
            'createdAt': self.created_at.isoformat() if self.created_at else None
        }


class Alert(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sensor_id = db.Column(db.String(50), default='SN-SEN-01')
    job_id = db.Column(db.Integer, db.ForeignKey('job.id'), nullable=True)
    severity = db.Column(db.String(15))  # warning, critical
    parameter = db.Column(db.String(30))  # O2, H2S, Methane, Link
    message = db.Column(db.String(255))
    trigger_value = db.Column(db.Float)
    threshold_value = db.Column(db.Float)
    acknowledged = db.Column(db.Boolean, default=False)
    acknowledged_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    acknowledged_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now)

    acknowledged_by = db.relationship('User', foreign_keys=[acknowledged_by_id])

    def data(self):
        return {
            'id': self.id,
            'sensorId': self.sensor_id or 'SN-SEN-01',
            'jobId': self.job_id,
            'severity': self.severity,
            'parameter': self.parameter,
            'message': self.message,
            'triggerValue': self.trigger_value,
            'thresholdValue': self.threshold_value,
            'acknowledged': self.acknowledged,
            'acknowledgedBy': self.acknowledged_by.public() if self.acknowledged_by else None,
            'acknowledgedAt': self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            'createdAt': self.created_at.isoformat() if self.created_at else None
        }


class AuditEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    entity = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, default=now)

    user = db.relationship('User', foreign_keys=[user_id])

    def data(self):
        return {
            'id': self.id,
            'user': self.user.public() if self.user else None,
            'action': self.action,
            'entity': self.entity,
            'entityId': self.entity_id,
            'details': self.details,
            'ipAddress': self.ip_address,
            'createdAt': self.created_at.isoformat() if self.created_at else None
        }
