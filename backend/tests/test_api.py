import os, sys, tempfile, io
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import create_app, db
from app.models import User, Equipment
import pytest
@pytest.fixture()
def client():
    app=create_app({'TESTING':True,'SQLALCHEMY_DATABASE_URI':'sqlite://','SECRET_KEY':'test','UPLOAD_FOLDER':tempfile.mkdtemp()})
    with app.app_context():
        db.create_all()
        for role in ['resident','resident_two','operator','supervisor','administrator']:
            role_name='resident' if role=='resident_two' else role
            u=User(name=role,email=f'{role}@x.test',role=role_name);u.set_password('pass');db.session.add(u)
        db.session.add(Equipment(name='Monitor',type='gas_monitor'));db.session.commit()
    yield app.test_client()
def auth(c,role): return {'Authorization':'Bearer '+c.post('/api/auth/login',json={'email':f'{role}@x.test','password':'pass'}).json['token']}
def test_health(client): assert client.get('/api/health').json['status']=='ok'
def test_resident_ownership_and_assignment(client):
    r=client.post('/api/complaints',headers=auth(client,'resident'),json={'title':'Overflow','description':'Street drain','category':'overflow'}); assert r.status_code==201
    cid=r.json['id']; operator=auth(client,'operator'); assert client.get('/api/complaints',headers=operator).json['total']==0
    job=client.post('/api/jobs',headers=auth(client,'supervisor'),json={'complaintId':cid,'operatorId':3,'equipmentId':1}); assert job.status_code==201
    assert client.get('/api/complaints',headers=operator).json['total']==1
def test_hazard_blocks_start(client):
    h=auth(client,'supervisor'); client.post('/api/sensors/simulate',headers=h,json={'scenario':'hazard'})
    r=client.post('/api/complaints',headers=auth(client,'resident'),json={'title':'Gas','description':'Odour','category':'odour'}); j=client.post('/api/jobs',headers=h,json={'complaintId':r.json['id'],'operatorId':3,'equipmentId':1}).json
    assert client.patch(f'/api/jobs/{j["id"]}/status',headers=auth(client,'operator'),json={'status':'in_progress'}).status_code==409

def test_full_workflow_evidence_audit_and_ownership(client):
    resident=auth(client,'resident'); supervisor=auth(client,'supervisor'); operator=auth(client,'operator'); admin=auth(client,'administrator')
    complaint=client.post('/api/complaints',headers=resident,json={'title':'Acceptance overflow','description':'Verified end-to-end complaint','category':'overflow','latitude':12.97,'longitude':77.59}).json
    # Another resident sees no records and cannot add inspection evidence to this complaint.
    assert client.get('/api/complaints',headers=auth(client,'resident_two')).json['total']==0
    denied={'image':(io.BytesIO(b'\x89PNG\r\n\x1a\ndenied'), 'denied.png')}
    assert client.post(f'/api/complaints/{complaint["id"]}/image',headers=auth(client,'resident_two'),data=denied,content_type='multipart/form-data').status_code==403
    image={'image':(io.BytesIO(b'\x89PNG\r\n\x1a\nacceptance'), 'inspection.png')}
    analysis=client.post(f'/api/complaints/{complaint["id"]}/image',headers=resident,data=image,content_type='multipart/form-data').json
    assert analysis['analysis']['reviewStatus']=='requires_human_review' and analysis['analysis']['confidence']==0
    job=client.post('/api/jobs',headers=supervisor,json={'complaintId':complaint['id'],'operatorId':3,'equipmentId':1,'priority':'high'}).json
    hazard=client.post('/api/sensors/simulate',headers=supervisor,json={'scenario':'hazard'}).json
    assert hazard['safe'] is False and client.get('/api/alerts',headers=supervisor).json['items']
    assert client.patch(f'/api/jobs/{job["id"]}/status',headers=operator,json={'status':'in_progress'}).status_code==409
    assert client.post('/api/sensors/simulate',headers=supervisor,json={'scenario':'recovery'}).json['safe'] is True
    assert client.patch(f'/api/jobs/{job["id"]}/status',headers=operator,json={'status':'in_progress','notes':'Remote inspection complete'}).status_code==200
    evidence={'image':(io.BytesIO(b'\x89PNG\r\n\x1a\ncompletion'), 'completion.png')}
    saved=client.post(f'/api/jobs/{job["id"]}/evidence',headers=operator,data=evidence,content_type='multipart/form-data')
    assert saved.status_code==201 and saved.json['job']['completionEvidencePath']
    complete=client.patch(f'/api/jobs/{job["id"]}/status',headers=operator,json={'status':'completed'}).json
    assert complete['status']=='completed' and complete['completionEvidencePath']
    events=client.get('/api/audit-events',headers=admin).json['items']
    assert any(e['action']=='uploaded completion evidence' for e in events) and any(e['action']=='denied unsafe entry' for e in events)

def test_completion_requires_evidence_and_priority_is_validated(client):
    resident=auth(client,'resident'); supervisor=auth(client,'supervisor'); operator=auth(client,'operator')
    complaint=client.post('/api/complaints',headers=resident,json={'title':'Evidence gate','description':'Test evidence gate','category':'blockage'}).json
    invalid=client.post('/api/jobs',headers=supervisor,json={'complaintId':complaint['id'],'operatorId':3,'equipmentId':1,'priority':'urgentish'})
    assert invalid.status_code==400
    job=client.post('/api/jobs',headers=supervisor,json={'complaintId':complaint['id'],'operatorId':3,'equipmentId':1}).json
    client.post('/api/sensors/simulate',headers=supervisor,json={'scenario':'recovery'})
    assert client.patch(f'/api/jobs/{job["id"]}/status',headers=operator,json={'status':'in_progress'}).status_code==200
    blocked=client.patch(f'/api/jobs/{job["id"]}/status',headers=operator,json={'status':'completed'})
    assert blocked.status_code==409
    assert 'evidence is required' in blocked.json['error']

def test_uploaded_images_require_authentication(client):
    resident=auth(client,'resident')
    complaint=client.post('/api/complaints',headers=resident,json={'title':'Private image','description':'Image access control','category':'blockage'}).json
    image={'image':(io.BytesIO(b'\x89PNG\r\n\x1a\nprivate-image'), 'private.png')}
    result=client.post(f'/api/complaints/{complaint["id"]}/image',headers=resident,data=image,content_type='multipart/form-data')
    assert result.status_code==200
    path=result.json['imagePath']
    assert client.get(path).status_code==401
    assert client.get(path,headers=resident).status_code==200
    assert client.get(path,headers=auth(client,'resident_two')).status_code==403


def test_real_ai_inference_pipeline(client):
    """Verifies genuine ONNX model inference and defect prediction."""
    resident = auth(client, 'resident')
    complaint = client.post('/api/complaints', headers=resident, json={
        'title': 'Test AI Crack Pipeline',
        'description': 'Evaluating neural defect classification on sample crack',
        'category': 'structural_damage'
    }).json
    cid = complaint['id']

    from app.ai.model_generator import SAMPLES_DIR
    sample_crack = os.path.join(SAMPLES_DIR, 'crack_structural.png')
    with open(sample_crack, 'rb') as f:
        crack_bytes = f.read()

    data = {'image': (io.BytesIO(crack_bytes), 'crack_inspection.png')}
    res = client.post(f'/api/complaints/{cid}/image', headers=resident, data=data, content_type='multipart/form-data')
    assert res.status_code == 200
    body = res.json
    assert 'analysis' in body
    analysis = body['analysis']
    assert analysis['defectClass'] == 'crack'
    assert analysis['confidencePct'] >= 70.0
    assert analysis['severityRecommendation'] == 'high'
    assert 'probabilities' in analysis
    assert 'probabilities' in analysis and 'crack' in analysis['probabilities']
    assert 'edge_density_pct' in analysis['featureMetrics']


def test_supervisor_review_ai_defect(client):
    """Verifies that an authorized supervisor can confirm or correct an AI defect prediction."""
    resident = auth(client, 'resident')
    supervisor = auth(client, 'supervisor')

    complaint = client.post('/api/complaints', headers=resident, json={
        'title': 'Corrosion review complaint',
        'description': 'Pipe wall corrosion test',
        'category': 'structural_damage'
    }).json
    cid = complaint['id']

    from app.ai.model_generator import SAMPLES_DIR
    sample_corrosion = os.path.join(SAMPLES_DIR, 'corrosion_chemical.png')
    with open(sample_corrosion, 'rb') as f:
        img_bytes = f.read()

    res = client.post(f'/api/complaints/{cid}/image', headers=resident, data={'image': (io.BytesIO(img_bytes), 'corrosion.png')}, content_type='multipart/form-data')
    assert res.status_code == 200

    # Supervisor reviews the defect
    review = client.post(f'/api/complaints/{cid}/review-ai', headers=supervisor, json={
        'confirmedDefect': 'corrosion',
        'notes': 'Chemical attack verified on crown. Recommended sacrificial zinc anode.'
    })
    assert review.status_code == 200
    rev_body = review.json['analysis']
    assert rev_body['humanReviewed'] is True
    assert rev_body['humanConfirmedDefect'] == 'corrosion'
    assert 'sacrificial zinc' in rev_body['humanNotes']


def test_priority_recommendation_and_override(client):
    """Tests multi-factor deterministic prioritization and authorized override with mandatory audit."""
    resident = auth(client, 'resident')
    supervisor = auth(client, 'supervisor')

    # Create complaint with hospital keyword
    c = client.post('/api/complaints', headers=resident, json={
        'title': 'Drain overflow near Apollo Hospital casualty',
        'description': 'Biohazard overflow right next to emergency room',
        'category': 'overflow',
        'urgency': 'critical',
        'latitude': 12.9716,
        'longitude': 77.5946,
        'locationLabel': 'Apollo Hospital Emergency Gate'
    }).json
    cid = c['id']

    details = client.get(f'/api/complaints/{cid}', headers=resident).json
    assert details['priorityRecommendation'] is not None
    rec = details['priorityRecommendation']
    assert rec['suggestedPriority'] in ('high', 'critical')
    assert rec['calculatedScore'] >= 60

    # Supervisor overrides priority with valid reason
    override = client.post(f'/api/complaints/{cid}/override-priority', headers=supervisor, json={
        'priority': 'critical',
        'reason': 'Direct casualty entrance contamination confirmed by field inspector.'
    })
    assert override.status_code == 200
    assert override.json['urgency'] == 'critical'
    assert override.json.get('priorityOverridden') is True


def test_stale_sensor_blocks_entry(client):
    """Verifies that stale or missing telemetry strictly blocks job start."""
    supervisor = auth(client, 'supervisor')
    operator = auth(client, 'operator')
    resident = auth(client, 'resident')

    # Seed an old sensor reading (> 300 seconds ago)
    from datetime import datetime, timezone, timedelta
    from app.models import SensorReading
    with client.application.app_context():
        old_time = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.session.add(SensorReading(
            sensor_id='SN-SEN-01',
            oxygen=20.9,
            h2s=1.0,
            methane=0.1,
            connected=True,
            created_at=old_time
        ))
        db.session.commit()

    c = client.post('/api/complaints', headers=resident, json={
        'title': 'Stale test',
        'description': 'Stale sensor test',
        'category': 'blockage'
    }).json
    job = client.post('/api/jobs', headers=supervisor, json={
        'complaintId': c['id'],
        'operatorId': 3,
        'equipmentId': 1
    }).json

    # Attempt to start job with stale reading -> must be blocked
    attempt = client.patch(f'/api/jobs/{job["id"]}/status', headers=operator, json={'status': 'in_progress'})
    assert attempt.status_code == 409
    assert 'stale' in attempt.json['error'].lower()


def test_reports_and_csv_exports(client):
    """Verifies reporting KPI aggregation and CSV download endpoints."""
    supervisor = auth(client, 'supervisor')
    summary = client.get('/api/reports/summary', headers=supervisor)
    assert summary.status_code == 200
    s = summary.json
    assert 'totalComplaints' in s
    assert 'equipmentAvailable' in s
    assert 'byCategory' in s
    assert 'byPriority' in s

    complaints_csv = client.get('/api/reports/complaints.csv', headers=supervisor)
    assert complaints_csv.status_code == 200
    assert complaints_csv.mimetype == 'text/csv'
    assert 'Complaint ID,Reference' in complaints_csv.text

    audit_csv = client.get('/api/reports/safety-audit.csv', headers=supervisor)
    assert audit_csv.status_code == 200
    assert audit_csv.mimetype == 'text/csv'
    assert 'Alert ID,Sensor ID' in audit_csv.text


def test_resident_registration_and_login(client):
    """Verifies secure public registration for residents and login flow."""
    reg = client.post('/api/auth/register', json={
        'name': 'New Resident Test',
        'email': 'newresident@example.com',
        'password': 'SecurePassword123!'
    })
    assert reg.status_code == 201
    assert 'token' in reg.json
    assert reg.json['user']['role'] == 'resident'

    login = client.post('/api/auth/login', json={
        'email': 'newresident@example.com',
        'password': 'SecurePassword123!'
    })
    assert login.status_code == 200
    assert 'token' in login.json
