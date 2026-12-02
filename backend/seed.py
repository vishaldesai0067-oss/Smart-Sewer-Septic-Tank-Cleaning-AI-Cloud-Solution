"""
SafeSewer AI Database Seeder.
Initializes reproducible demonstration data for academic evaluations.
"""

import argparse
import os
import shutil
import json
from datetime import datetime, timezone, timedelta
from app import create_app, db
from app.models import (
    User, Equipment, Complaint, Job, SensorReading,
    Alert, AuditEvent, InspectionAnalysis, PriorityRecommendation
)
from app.ai.model_generator import build_onnx_model, generate_sample_images, SAMPLES_DIR

parser = argparse.ArgumentParser(description='Seed SafeSewer demonstration database.')
parser.add_argument('--reset', action='store_true', help='Reset and rebuild all database tables and seed records.')
args = parser.parse_args()

app = create_app()

with app.app_context():
    # Ensure AI model and samples exist
    build_onnx_model()
    generate_sample_images()

    if args.reset:
        print("Resetting database schema...")
        db.drop_all()

    db.create_all()

    if not User.query.first():
        print("Seeding demonstration accounts and operational data...")

        # 1. User Accounts
        demo_users = [
            ('Asha Resident', 'resident@safesewer.local', 'resident'),
            ('Omar Operator', 'operator@safesewer.local', 'operator'),
            ('Sonia Supervisor', 'supervisor@safesewer.local', 'supervisor'),
            ('Ada Administrator', 'admin@safesewer.local', 'administrator')
        ]
        created_users = {}
        for name, email, role in demo_users:
            u = User(name=name, email=email, role=role)
            u.set_password('DemoPass123!')
            db.session.add(u)
            created_users[role] = u

        db.session.flush()

        # 2. Equipment Fleet
        equipment_list = [
            Equipment(name='Heavy Vacuum Tanker 01', type='vacuum_truck', status='assigned'),
            Equipment(name='Industrial Hydro-Jetting Rig 02', type='jetting_machine', status='available'),
            Equipment(name='Multi-Gas Atmospheric Detector 04', type='gas_monitor', status='available'),
            Equipment(name='CCTV Pipe Inspection Crawler 01', type='cctv_crawler', status='available'),
            Equipment(name='Confined Space Retrieval Tripod & Winch', type='safety_harness', status='available')
        ]
        db.session.add_all(equipment_list)
        db.session.flush()

        # 3. Copy sample inspection images to uploads
        upload_dir = app.config['UPLOAD_FOLDER']
        os.makedirs(upload_dir, exist_ok=True)

        sample_crack_img = 'sample_crack_demo.png'
        sample_sediment_img = 'sample_sediment_demo.png'
        sample_normal_img = 'sample_normal_demo.png'

        if os.path.exists(os.path.join(SAMPLES_DIR, 'crack_structural.png')):
            shutil.copy(os.path.join(SAMPLES_DIR, 'crack_structural.png'), os.path.join(upload_dir, sample_crack_img))
        if os.path.exists(os.path.join(SAMPLES_DIR, 'deposit_sediment.png')):
            shutil.copy(os.path.join(SAMPLES_DIR, 'deposit_sediment.png'), os.path.join(upload_dir, sample_sediment_img))
        if os.path.exists(os.path.join(SAMPLES_DIR, 'normal_clear.png')):
            shutil.copy(os.path.join(SAMPLES_DIR, 'normal_clear.png'), os.path.join(upload_dir, sample_normal_img))

        # 4. Realistic Complaints with AI Analyses and Priority Recommendations
        c1 = Complaint(
            resident_id=created_users['resident'].id,
            title='Severe storm drain overflow near hospital junction',
            description='Blackwater sewage overflowing onto public walkway near District General Hospital casualty entrance. Strong offensive gas odour and standing effluent.',
            category='overflow',
            urgency='critical',
            status='assigned',
            latitude=12.9716,
            longitude=77.5946,
            location_label='District Hospital North Gate, Bengaluru',
            image_path=sample_crack_img,
            priority_score=85.0
        )
        db.session.add(c1)
        db.session.flush()

        # AI Analysis for C1
        ai1 = InspectionAnalysis(
            complaint_id=c1.id,
            image_path=sample_crack_img,
            model_name='SewerNet-Mobile-v1.0 (ONNX)',
            model_version='1.0.0',
            defect_class='crack',
            defect_display_name='Structural Crack / Fracture',
            confidence=0.88,
            severity_recommendation='high',
            all_probabilities=json.dumps({'crack': 0.88, 'joint_defect': 0.06, 'deformation': 0.03, 'normal_clear': 0.03}),
            feature_metrics=json.dumps({'edge_density_pct': 4.15, 'crack_fissure_pct': 1.06, 'texture_roughness_index': 13.76}),
            explanation='Longitudinal structural fracture detected in pipe barrel. Poses collapse and infiltration hazard.',
            requires_human_review=True,
            human_reviewed=True,
            human_reviewer_id=created_users['supervisor'].id,
            human_confirmed_defect='crack',
            human_notes='Confirmed 3mm structural fracture along crown joint. Requires mechanical sleeve.',
            reviewed_at=datetime.now(timezone.utc)
        )
        db.session.add(ai1)

        rec1 = PriorityRecommendation(
            complaint_id=c1.id,
            suggested_priority='critical',
            calculated_score=85,
            contributing_factors=json.dumps([
                {'factor': 'Category Risk (Overflow)', 'points': 30, 'description': 'Biohazard risk'},
                {'factor': 'AI Defect Analysis (Crack)', 'points': 22, 'description': 'Verified structural fracture'},
                {'factor': 'Vulnerable Infrastructure Exposure', 'points': 15, 'description': 'Adjacent to hospital facility'},
                {'factor': 'Reported Urgency (Critical)', 'points': 18, 'description': 'High public impact'}
            ]),
            missing_information=json.dumps([]),
            explanation="Recommended priority 'CRITICAL' based on aggregate score of 85/100.",
            human_review_required=True
        )
        db.session.add(rec1)

        c2 = Complaint(
            resident_id=created_users['resident'].id,
            title='Sediment deposition and flow blockage in secondary line',
            description='Slow drainage and grease/silt accumulation observed during routine visual inspection at Ward 6 market corner.',
            category='blockage',
            urgency='medium',
            status='submitted',
            latitude=12.9750,
            longitude=77.6010,
            location_label='Ward 6 Central Market, 4th Cross',
            image_path=sample_sediment_img,
            priority_score=55.0
        )
        db.session.add(c2)
        db.session.flush()

        ai2 = InspectionAnalysis(
            complaint_id=c2.id,
            image_path=sample_sediment_img,
            model_name='SewerNet-Mobile-v1.0 (ONNX)',
            model_version='1.0.0',
            defect_class='deposit',
            defect_display_name='Silt / Sediment Deposit',
            confidence=0.91,
            severity_recommendation='medium',
            all_probabilities=json.dumps({'deposit': 0.91, 'normal_clear': 0.05, 'crack': 0.04}),
            feature_metrics=json.dumps({'invert_mound_pct': 27.58, 'texture_roughness_index': 16.14}),
            explanation='Heavy accumulation of silt, sediment and grease at pipe invert. Hydraulic constriction.',
            requires_human_review=False
        )
        db.session.add(ai2)

        rec2 = PriorityRecommendation(
            complaint_id=c2.id,
            suggested_priority='medium',
            calculated_score=55,
            contributing_factors=json.dumps([
                {'factor': 'Category Risk (Blockage)', 'points': 20, 'description': 'Hydraulic constriction'},
                {'factor': 'AI Defect Analysis (Deposit)', 'points': 14, 'description': 'Silt mound verified by computer vision'},
                {'factor': 'Reported Urgency (Medium)', 'points': 10, 'description': 'Moderate flow impedance'},
                {'factor': 'Vulnerable Infrastructure Exposure', 'points': 11, 'description': 'Proximity to commercial market'}
            ]),
            missing_information=json.dumps([]),
            explanation="Recommended priority 'MEDIUM' based on aggregate score of 55/100.",
            human_review_required=False
        )
        db.session.add(rec2)

        # 5. Maintenance Job for Complaint 1
        job1 = Job(
            complaint_id=c1.id,
            operator_id=created_users['operator'].id,
            equipment_id=equipment_list[0].id,
            status='assigned',
            priority='critical',
            notes='Initial dispatch for hydro-vacuum desilting and temporary containment.',
            safety_authorized=False
        )
        db.session.add(job1)
        db.session.flush()

        # 6. Current Sensor Readings & History
        now_dt = datetime.now(timezone.utc)
        for offset_min in range(15, 0, -1):
            t = now_dt - timedelta(minutes=offset_min)
            r = SensorReading(
                sensor_id='SN-SEN-01',
                location_label='Ward 6 Trunk Sewer Access Chamber 4',
                oxygen=20.9,
                h2s=1.8,
                methane=0.14,
                temperature=24.2,
                connected=True,
                created_at=t
            )
            db.session.add(r)

        # Latest reading (fresh & safe)
        db.session.add(SensorReading(
            sensor_id='SN-SEN-01',
            location_label='Ward 6 Trunk Sewer Access Chamber 4',
            oxygen=20.8,
            h2s=1.5,
            methane=0.12,
            temperature=24.1,
            connected=True,
            created_at=now_dt
        ))

        # 7. Audit Trail Events
        db.session.add(AuditEvent(
            user_id=created_users['administrator'].id,
            action='system initialized',
            entity='system',
            entity_id=0,
            details='Database schema seeded and initialized with demo accounts and model weights.'
        ))
        db.session.add(AuditEvent(
            user_id=created_users['supervisor'].id,
            action='assigned',
            entity='job',
            entity_id=job1.id,
            details=f"Assigned Job #{job1.id} to Operator Omar Operator with Heavy Vacuum Tanker 01"
        ))

        db.session.commit()
        print("\nDemo Database Seeding Complete!")
        print("--------------------------------------------------")
        print("Admin:       admin@safesewer.local      / DemoPass123!")
        print("Supervisor:  supervisor@safesewer.local / DemoPass123!")
        print("Operator:    operator@safesewer.local   / DemoPass123!")
        print("Resident:    resident@safesewer.local   / DemoPass123!")
        print("--------------------------------------------------")
    else:
        print("Database already contains data; no seed changes made. Use --reset to re-seed.")
