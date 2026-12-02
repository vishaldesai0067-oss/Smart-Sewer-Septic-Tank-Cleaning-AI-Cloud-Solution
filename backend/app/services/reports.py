"""
Reporting and Analytics Service.
Aggregates municipal operational KPIs, complaint resolution timelines,
AI inspection verification rates, safety incidents, and formats CSV exports.
"""

from io import StringIO
import csv
from datetime import datetime, timezone
from typing import Dict, Any, List
from sqlalchemy import func
from ..models import Complaint, Job, Alert, Equipment, InspectionAnalysis, AuditEvent, User


def get_reporting_summary() -> Dict[str, Any]:
    """Computes comprehensive operational and academic metrics."""
    complaints = Complaint.query.all()
    jobs = Job.query.all()
    alerts = Alert.query.all()
    equipment = Equipment.query.all()
    analyses = InspectionAnalysis.query.all()

    # Resolution time calculations for completed jobs
    resolution_times_hours = []
    for j in jobs:
        if j.status == 'completed' and j.created_at and j.completed_at:
            t_start = j.created_at.replace(tzinfo=timezone.utc) if j.created_at.tzinfo is None else j.created_at
            t_end = j.completed_at.replace(tzinfo=timezone.utc) if j.completed_at.tzinfo is None else j.completed_at
            delta_h = (t_end - t_start).total_seconds() / 3600.0
            if delta_h >= 0:
                resolution_times_hours.append(delta_h)

    avg_resolution_hours = round(sum(resolution_times_hours) / max(len(resolution_times_hours), 1), 1) if resolution_times_hours else 0.0

    # Categorization counts
    category_counts = {}
    for c in complaints:
        cat = c.category or 'other'
        category_counts[cat] = category_counts.get(cat, 0) + 1

    # Priority counts
    priority_counts = {'low': 0, 'medium': 0, 'high': 0, 'critical': 0}
    for c in complaints:
        urg = (c.urgency or 'medium').lower()
        if urg in priority_counts:
            priority_counts[urg] += 1

    # AI defect distribution
    ai_defect_counts = {}
    human_reviewed_count = 0
    human_concurrence_count = 0
    for a in analyses:
        d = a.defect_class or 'unclassified'
        ai_defect_counts[d] = ai_defect_counts.get(d, 0) + 1
        if a.human_reviewed:
            human_reviewed_count += 1
            if a.human_confirmed_defect and a.human_confirmed_defect == a.defect_class:
                human_concurrence_count += 1

    concurrence_rate = round((human_concurrence_count / max(human_reviewed_count, 1)) * 100.0, 1) if human_reviewed_count else 0.0

    # Job status distribution
    job_status_counts = {'assigned': 0, 'in_progress': 0, 'completed': 0, 'blocked': 0, 'cancelled': 0}
    for j in jobs:
        st = j.status or 'assigned'
        job_status_counts[st] = job_status_counts.get(st, 0) + 1

    return {
        'totalComplaints': len(complaints),
        'openComplaints': sum(c.status in ('submitted', 'reviewed') for c in complaints),
        'assignedJobs': job_status_counts.get('assigned', 0),
        'inProgressJobs': job_status_counts.get('in_progress', 0),
        'completedJobs': job_status_counts.get('completed', 0),
        'blockedJobs': job_status_counts.get('blocked', 0),
        'totalAlerts': len(alerts),
        'activeAlerts': sum(not a.acknowledged for a in alerts),
        'equipmentTotal': len(equipment),
        'equipmentAvailable': sum(e.status == 'available' for e in equipment),
        'avgResolutionHours': avg_resolution_hours,
        'aiInspectionsCompleted': len(analyses),
        'humanReviewRatePct': round((human_reviewed_count / max(len(analyses), 1)) * 100.0, 1) if analyses else 0.0,
        'aiHumanConcurrenceRatePct': concurrence_rate,
        'byCategory': category_counts,
        'byPriority': priority_counts,
        'byJobStatus': job_status_counts,
        'byAiDefect': ai_defect_counts
    }


def export_complaints_csv() -> str:
    """Generates standard CSV export for municipal complaints."""
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Complaint ID', 'Reference', 'Resident Name', 'Title', 'Category',
        'Urgency', 'Calculated Priority', 'Status', 'Location Landmark',
        'Latitude', 'Longitude', 'Has Inspection Image', 'Created At'
    ])
    for c in Complaint.query.order_by(Complaint.created_at.desc()):
        writer.writerow([
            c.id,
            f"SS-{str(c.id).padStart(5, '0')}" if hasattr(str(c.id), 'padStart') else f"SS-{c.id:05d}",
            c.resident.name if c.resident else 'Unknown',
            c.title,
            c.category,
            c.urgency,
            c.urgency,  # Can also link to priority recommendation
            c.status,
            c.location_label or '',
            f"{c.latitude:.5f}" if c.latitude is not None else '',
            f"{c.longitude:.5f}" if c.longitude is not None else '',
            'Yes' if c.image_path else 'No',
            c.created_at.isoformat() if c.created_at else ''
        ])
    return output.getvalue()


def export_safety_audit_csv() -> str:
    """Generates standard CSV export for atmospheric safety and compliance audit."""
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Alert ID', 'Sensor ID', 'Severity', 'Parameter', 'Message',
        'Trigger Value', 'Threshold Limit', 'Acknowledged', 'Acknowledged By',
        'Created At'
    ])
    for a in Alert.query.order_by(Alert.created_at.desc()):
        ack_by_name = a.acknowledged_by.name if hasattr(a, 'acknowledged_by') and a.acknowledged_by else ''
        writer.writerow([
            a.id,
            a.sensor_id or 'SN-SEN-01',
            a.severity,
            a.parameter or '',
            a.message,
            a.trigger_value if a.trigger_value is not None else '',
            a.threshold_value if a.threshold_value is not None else '',
            'Yes' if a.acknowledged else 'No',
            ack_by_name,
            a.created_at.isoformat() if a.created_at else ''
        ])
    return output.getvalue()
