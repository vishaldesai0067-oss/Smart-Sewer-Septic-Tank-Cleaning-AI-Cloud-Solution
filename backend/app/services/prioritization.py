"""
Intelligent Complaint Prioritization Service.
Computes transparent, deterministic multi-factor priority scores (0-100)
combining category risk, AI computer-vision defect findings, geographic recurrence,
aging duration, and sensitive infrastructure exposure.
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
import math


CATEGORY_BASE_SCORES = {
    'overflow': 30,           # Immediate public health biohazard
    'structural_damage': 35,  # Sinkhole / pipe collapse hazard
    'odour': 25,              # Hazardous gas release indicator
    'blockage': 20,           # Hydraulic stoppage
    'other': 10
}

DEFECT_IMPACT_SCORES = {
    'deformation': 30,
    'crack': 25,
    'corrosion': 20,
    'root': 20,
    'deposit': 15,
    'joint_defect': 15,
    'normal_clear': -10
}

SENSITIVE_LANDMARK_KEYWORDS = [
    'hospital', 'clinic', 'school', 'kindergarten', 'daycare',
    'market', 'nursing home', 'temple', 'mosque', 'church',
    'metro', 'station', 'bus terminal', 'playground'
]


def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates great-circle distance between two GPS coordinates in meters."""
    R = 6371000.0  # Earth radius in meters
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0)**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def recommend_complaint_priority(
    complaint,
    ai_analysis=None,
    recent_nearby_complaints: Optional[List[Any]] = None
) -> Dict[str, Any]:
    """
    Computes an explainable priority recommendation for a given complaint.
    Returns:
      - suggestedPriority: 'low' | 'medium' | 'high' | 'critical'
      - score: integer 0 - 100
      - contributingFactors: list of factor objects { factor, points, description }
      - missingInformation: list of missing elements
      - explanation: plain-language engineering summary
      - humanReviewRequired: boolean
    """
    factors = []
    missing_info = []
    total_score = 0

    # 1. Category Base Risk
    cat = (complaint.category or 'other').lower()
    base_pts = CATEGORY_BASE_SCORES.get(cat, 10)
    total_score += base_pts
    factors.append({
        'factor': f'Category Risk ({cat.replace("_", " ").title()})',
        'points': base_pts,
        'description': f'Base risk weighting for reported issue type {cat}.'
    })

    # 2. Resident-Reported Urgency
    urgency = (complaint.urgency or 'medium').lower()
    urgency_pts = {'critical': 20, 'high': 15, 'medium': 10, 'low': 5}.get(urgency, 10)
    total_score += urgency_pts
    factors.append({
        'factor': f'Reported Urgency ({urgency.title()})',
        'points': urgency_pts,
        'description': f'Initial reporter urgency assessment.'
    })

    # 3. AI Computer Vision Defect Finding
    if ai_analysis and ai_analysis.defect_class:
        defect = ai_analysis.defect_class
        conf = ai_analysis.confidence or 0.0
        defect_pts = DEFECT_IMPACT_SCORES.get(defect, 10)
        # Weight by model confidence
        effective_pts = int(round(defect_pts * min(conf, 1.0)))
        total_score += effective_pts
        factors.append({
            'factor': f'AI Defect Analysis ({defect.replace("_", " ").title()})',
            'points': effective_pts,
            'description': f'Detected {defect} with {round(conf * 100)}% model confidence.'
        })
    else:
        missing_info.append('No inspection imagery analyzed for structural defect confirmation.')

    # 4. Sensitive Infrastructure & Population Exposure
    text_corpus = f"{complaint.title or ''} {complaint.description or ''} {complaint.location_label or ''}".lower()
    found_keywords = [kw for kw in SENSITIVE_LANDMARK_KEYWORDS if kw in text_corpus]
    if found_keywords:
        exposure_pts = 15
        total_score += exposure_pts
        factors.append({
            'factor': 'Vulnerable Infrastructure Exposure',
            'points': exposure_pts,
            'description': f'Landmark indicates proximity to sensitive public site: {", ".join(found_keywords)}.'
        })

    # 5. Complaint Aging / Duration Unresolved
    created_at = complaint.created_at
    if created_at:
        # SQLite timestamps might be naive
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        elapsed_hours = (datetime.now(timezone.utc) - created_at).total_seconds() / 3600.0
        if elapsed_hours > 48.0:
            aging_pts = 15
            total_score += aging_pts
            factors.append({
                'factor': 'Critical SLA Aging (>48h Unresolved)',
                'points': aging_pts,
                'description': f'Complaint has remained unresolved for {int(elapsed_hours)} hours.'
            })
        elif elapsed_hours > 24.0:
            aging_pts = 10
            total_score += aging_pts
            factors.append({
                'factor': 'Elevated SLA Aging (>24h Unresolved)',
                'points': aging_pts,
                'description': f'Complaint has remained unresolved for {int(elapsed_hours)} hours.'
            })

    # 6. Geographic Chronic Recurrence
    if complaint.latitude is not None and complaint.longitude is not None:
        if recent_nearby_complaints:
            # Check other complaints within 500m
            recurrence_count = 0
            for other in recent_nearby_complaints:
                if other.id != complaint.id and other.latitude is not None and other.longitude is not None:
                    dist = haversine_distance_meters(
                        complaint.latitude, complaint.longitude,
                        other.latitude, other.longitude
                    )
                    if dist <= 500.0:
                        recurrence_count += 1
            if recurrence_count > 0:
                rec_pts = min(recurrence_count * 5, 15)
                total_score += rec_pts
                factors.append({
                    'factor': f'Localized Recurrence ({recurrence_count} nearby issues)',
                    'points': rec_pts,
                    'description': f'{recurrence_count} complaints within 500m indicate recurring drainage section failure.'
                })
    else:
        missing_info.append('Geographic GPS coordinates not supplied; spatial recurrence could not be evaluated.')

    # Clamp total score between 0 and 100
    final_score = max(0, min(100, total_score))

    # Priority mapping
    if final_score >= 80:
        suggested_priority = 'critical'
    elif final_score >= 60:
        suggested_priority = 'high'
    elif final_score >= 35:
        suggested_priority = 'medium'
    else:
        suggested_priority = 'low'

    # Human review determination
    human_review_required = (
        suggested_priority in ('high', 'critical') or
        (ai_analysis and ai_analysis.requires_human_review) or
        len(missing_info) > 0
    )

    explanation = (
        f"Recommended priority '{suggested_priority.upper()}' based on aggregate score of {final_score}/100. "
        f"Key drivers: {', '.join([f['factor'] for f in factors[:3]])}."
    )

    return {
        'suggestedPriority': suggested_priority,
        'calculatedScore': final_score,
        'contributingFactors': factors,
        'missingInformation': missing_info,
        'explanation': explanation,
        'humanReviewRequired': human_review_required
    }
