"""
Confined-Space Atmospheric Safety Monitoring Service.
Evaluates multi-gas sensor readings against occupational safety standards
(OSHA 1910.146 / NIOSH / DGMS confined space thresholds), handles stale-data detection,
and enforces physical entry safety gates.
"""

import os
from datetime import datetime, timezone
from typing import Dict, Any, Tuple, Optional

# Configurable demonstration thresholds based on OSHA 1910.146 confined space standards:
O2_MIN = float(os.getenv('SAFE_O2_MIN', '19.5'))                     # Vol %
O2_MAX = float(os.getenv('SAFE_O2_MAX', '23.5'))                     # Vol %
H2S_WARNING_PPM = float(os.getenv('SAFE_H2S_WARN_PPM', '5.0'))       # ppm
H2S_MAX_PPM = float(os.getenv('SAFE_H2S_MAX_PPM', '10.0'))           # ppm (OSHA PEL ceiling)
METHANE_WARN_VOL = float(os.getenv('SAFE_CH4_WARN_VOL', '0.25'))     # 5% LEL (LEL = 5.0% vol)
METHANE_MAX_VOL = float(os.getenv('SAFE_CH4_MAX_VOL', '0.50'))       # 10% LEL (OSHA limit)
MAX_STALE_SECONDS = int(os.getenv('SENSOR_MAX_AGE_SECONDS', '120'))  # Stale data threshold

# Standard 4-state safety classifications:
STATE_NORMAL = 'NORMAL'
STATE_WARNING = 'WARNING'
STATE_UNSAFE = 'UNSAFE'
STATE_STALE_OFFLINE = 'STALE_OFFLINE'


def evaluate_sensor_safety(reading) -> Dict[str, Any]:
    """
    Evaluates atmospheric gas levels and hardware telemetry for safety status.
    Returns:
      - safetyState: 'NORMAL' | 'WARNING' | 'UNSAFE' | 'STALE_OFFLINE'
      - isEntryPermitted: boolean (True ONLY if NORMAL, never in WARNING, UNSAFE, or STALE)
      - statusMessage: descriptive explanation
      - details: dictionary of gas evaluations, age, and alerts
      - thresholdViolations: list of any active violations
    """
    now = datetime.now(timezone.utc)

    if not reading:
        return {
            'safetyState': STATE_STALE_OFFLINE,
            'isEntryPermitted': False,
            'statusMessage': 'No sensor telemetry available for this location. Entry prohibited.',
            'thresholdViolations': ['Missing sensor telemetry'],
            'evaluatedAt': now.isoformat(),
            'standardDisclaimer': (
                'Academic safety simulation only. Software check does not replace '
                'certified multi-gas detectors, mechanical ventilation, or confined-space entry permits.'
            )
        }

    # Verify connection status
    if not reading.connected:
        return {
            'safetyState': STATE_STALE_OFFLINE,
            'isEntryPermitted': False,
            'statusMessage': 'Sensor hardware reports offline or disconnected telemetry link.',
            'thresholdViolations': ['Sensor telemetry link disconnected'],
            'evaluatedAt': now.isoformat(),
            'standardDisclaimer': (
                'Academic safety simulation only. Software check does not replace '
                'certified multi-gas detectors, mechanical ventilation, or confined-space entry permits.'
            )
        }

    # Verify timestamp freshness (SQLite may return naive datetime)
    reading_time = reading.created_at
    if reading_time.tzinfo is None:
        reading_time = reading_time.replace(tzinfo=timezone.utc)

    age_seconds = (now - reading_time).total_seconds()
    if age_seconds > MAX_STALE_SECONDS:
        return {
            'safetyState': STATE_STALE_OFFLINE,
            'isEntryPermitted': False,
            'statusMessage': f'Sensor reading is stale ({int(age_seconds)}s old, limit {MAX_STALE_SECONDS}s). Real-time telemetry required.',
            'thresholdViolations': [f'Telemetry is stale ({int(age_seconds)}s old)'],
            'ageSeconds': round(age_seconds, 1),
            'evaluatedAt': now.isoformat(),
            'standardDisclaimer': (
                'Academic safety simulation only. Software check does not replace '
                'certified multi-gas detectors, mechanical ventilation, or confined-space entry permits.'
            )
        }

    # Verify presence of all required parameters
    o2 = reading.oxygen
    h2s = reading.h2s
    ch4 = reading.methane

    if o2 is None or h2s is None or ch4 is None:
        return {
            'safetyState': STATE_STALE_OFFLINE,
            'isEntryPermitted': False,
            'statusMessage': 'One or more required atmospheric gas measurements (O2, H2S, CH4) are missing.',
            'thresholdViolations': ['Incomplete gas telemetry'],
            'evaluatedAt': now.isoformat(),
            'standardDisclaimer': (
                'Academic safety simulation only. Software check does not replace '
                'certified multi-gas detectors, mechanical ventilation, or confined-space entry permits.'
            )
        }

    # Plausibility checks (reject impossible hardware glitches)
    if not (0.0 <= o2 <= 30.0 and 0.0 <= h2s <= 1000.0 and 0.0 <= ch4 <= 100.0):
        return {
            'safetyState': STATE_UNSAFE,
            'isEntryPermitted': False,
            'statusMessage': 'Telemetry values exceed physical plausibility limits. Possible hardware sensor failure.',
            'thresholdViolations': ['Hardware sensor implausibility glitch'],
            'evaluatedAt': now.isoformat(),
            'standardDisclaimer': (
                'Academic safety simulation only. Software check does not replace '
                'certified multi-gas detectors, mechanical ventilation, or confined-space entry permits.'
            )
        }

    critical_violations = []
    warning_violations = []

    # 1. Oxygen evaluation
    if o2 < O2_MIN:
        critical_violations.append(f"Oxygen deficiency: {o2:.1f}% Vol (Safe minimum: {O2_MIN}% Vol — Asphyxiation hazard)")
    elif o2 > O2_MAX:
        critical_violations.append(f"Oxygen enrichment: {o2:.1f}% Vol (Safe maximum: {O2_MAX}% Vol — Extreme fire hazard)")

    # 2. Hydrogen Sulfide evaluation
    if h2s > H2S_MAX_PPM:
        critical_violations.append(f"Toxic H2S gas: {h2s:.1f} ppm (OSHA PEL ceiling: {H2S_MAX_PPM} ppm — Toxic respiratory danger)")
    elif h2s > H2S_WARNING_PPM:
        warning_violations.append(f"Elevated H2S gas: {h2s:.1f} ppm (Advisory threshold: {H2S_WARNING_PPM} ppm)")

    # 3. Methane evaluation
    if ch4 > METHANE_MAX_VOL:
        critical_violations.append(f"Explosive Methane: {ch4:.2f}% Vol (10% LEL limit: {METHANE_MAX_VOL}% Vol — Explosion hazard)")
    elif ch4 > METHANE_WARN_VOL:
        warning_violations.append(f"Elevated Methane: {ch4:.2f}% Vol (5% LEL advisory: {METHANE_WARN_VOL}% Vol)")

    # Determine composite state
    if critical_violations:
        safety_state = STATE_UNSAFE
        is_permitted = False
        status_msg = "CRITICAL ATMOSPHERIC HAZARD: " + "; ".join(critical_violations)
    elif warning_violations:
        safety_state = STATE_WARNING
        is_permitted = False  # Caution: warning state blocks physical entry until verified
        status_msg = "ATMOSPHERIC WARNING: " + "; ".join(warning_violations)
    else:
        safety_state = STATE_NORMAL
        is_permitted = True
        status_msg = f"Normal atmospheric readings (O2: {o2:.1f}%, H2S: {h2s:.1f} ppm, CH4: {ch4:.2f}%). Entry checklist still required."

    return {
        'safetyState': safety_state,
        'isEntryPermitted': is_permitted,
        'statusMessage': status_msg,
        'thresholdViolations': critical_violations + warning_violations,
        'gasLevels': {
            'oxygen': {'value': o2, 'unit': '% Vol', 'status': 'critical' if o2 < O2_MIN or o2 > O2_MAX else 'normal'},
            'h2s': {'value': h2s, 'unit': 'ppm', 'status': 'critical' if h2s > H2S_MAX_PPM else ('warning' if h2s > H2S_WARNING_PPM else 'normal')},
            'methane': {'value': ch4, 'unit': '% Vol', 'status': 'critical' if ch4 > METHANE_MAX_VOL else ('warning' if ch4 > METHANE_WARN_VOL else 'normal')}
        },
        'ageSeconds': round(age_seconds, 1),
        'evaluatedAt': now.isoformat(),
        'standardDisclaimer': (
            'Demonstration safety interlock based on OSHA 1910.146 thresholds. '
            'This software does not replace certified gas detectors, forced-air ventilation, or trained safety standby personnel.'
        )
    }
