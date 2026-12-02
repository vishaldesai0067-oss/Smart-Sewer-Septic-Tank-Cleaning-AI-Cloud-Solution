# SafeSewer AI — Database Schema Specification

## 1. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    USER ||--o{ COMPLAINT : submits
    USER ||--o{ JOB : operates
    USER ||--o{ AUDIT_EVENT : triggers
    USER ||--o{ INSPECTION_ANALYSIS : reviews
    USER ||--o{ PRIORITY_RECOMMENDATION : overrides
    USER ||--o{ ALERT : acknowledges

    COMPLAINT ||--o| JOB : generates
    COMPLAINT ||--o| INSPECTION_ANALYSIS : evaluates
    COMPLAINT ||--o{ PRIORITY_RECOMMENDATION : calculates

    EQUIPMENT ||--o{ JOB : assigned_to
    JOB ||--o{ SENSOR_READING : monitors
    JOB ||--o{ ALERT : triggers
    JOB ||--o{ INSPECTION_ANALYSIS : post_remediation_evidence
```

## 2. Table Definitions

### `user`
- `id` (INTEGER, PK): Unique identifier
- `name` (VARCHAR(100), NOT NULL): Full name
- `email` (VARCHAR(120), UNIQUE, NOT NULL): Login email
- `password_hash` (VARCHAR(256), NOT NULL): PBKDF2:SHA-256 password hash
- `role` (VARCHAR(20), NOT NULL): `resident` | `operator` | `supervisor` | `administrator`
- `created_at` (DATETIME): Registration timestamp

### `complaint`
- `id` (INTEGER, PK): Primary key
- `resident_id` (INTEGER, FK $\to$ `user.id`): Reporter
- `title` (VARCHAR(120), NOT NULL): Issue summary
- `description` (TEXT, NOT NULL): Detailed problem narrative
- `category` (VARCHAR(40), NOT NULL): `overflow` | `blockage` | `odour` | `structural_damage` | `other`
- `urgency` (VARCHAR(15)): `low` | `medium` | `high` | `critical`
- `status` (VARCHAR(25)): `submitted` | `reviewed` | `assigned` | `in_progress` | `completed` | `rejected`
- `latitude` (FLOAT): Geographic GPS latitude (-90 to 90)
- `longitude` (FLOAT): Geographic GPS longitude (-180 to 180)
- `location_label` (VARCHAR(255)): Human-readable address / landmark
- `image_path` (VARCHAR(255)): Uploaded inspection photo filename
- `priority_score` (FLOAT): Calculated 0-100 score
- `priority_overridden` (BOOLEAN): Whether supervisor overrode priority
- `priority_override_reason` (TEXT): Mandatory override explanation
- `created_at`, `updated_at` (DATETIME): Timestamps

### `inspection_analysis`
- `id` (INTEGER, PK): Primary key
- `complaint_id` (INTEGER, FK $\to$ `complaint.id`): Associated complaint
- `job_id` (INTEGER, FK $\to$ `job.id`, NULLABLE): Associated job (for completion evidence)
- `image_path` (VARCHAR(255), NOT NULL): Analyzed photo path
- `model_name` (VARCHAR(100)): Model identifier (`SewerNet-Mobile-v1.0 (ONNX)`)
- `model_version` (VARCHAR(30)): Model release (`1.0.0`)
- `defect_class` (VARCHAR(50), NOT NULL): Predicted defect (`crack`, `deposit`, `root`, `corrosion`, `deformation`, `joint_defect`, `normal_clear`)
- `defect_display_name` (VARCHAR(100)): Formatted class label
- `confidence` (FLOAT): Softmax confidence score (0.0 to 1.0)
- `severity_recommendation` (VARCHAR(20)): Recommended severity (`low`, `medium`, `high`, `critical`)
- `all_probabilities` (TEXT): JSON dictionary of all 7 class probabilities
- `feature_metrics` (TEXT): JSON dictionary of explainable computer vision features
- `explanation` (TEXT): Plain-language civil engineering summary
- `requires_human_review` (BOOLEAN): Flagged if confidence $<65\%$ or severe defect
- `human_reviewed` (BOOLEAN): Review status
- `human_reviewer_id` (INTEGER, FK $\to$ `user.id`): Reviewing supervisor
- `human_confirmed_defect` (VARCHAR(50)): Human verdict
- `human_notes` (TEXT): Supervisor engineering notes
- `reviewed_at`, `created_at` (DATETIME): Timestamps

### `priority_recommendation`
- `id` (INTEGER, PK): Primary key
- `complaint_id` (INTEGER, FK $\to$ `complaint.id`): Target complaint
- `suggested_priority` (VARCHAR(20)): `low` | `medium` | `high` | `critical`
- `calculated_score` (INTEGER): Score between 0 and 100
- `contributing_factors` (TEXT): JSON array of points and explanations
- `missing_information` (TEXT): JSON array of missing factors
- `explanation` (TEXT): Plain-language scoring explanation
- `human_review_required` (BOOLEAN): Review trigger
- `overridden` (BOOLEAN): Whether supervisor altered priority
- `override_priority` (VARCHAR(20)): New priority
- `override_reason` (TEXT): Justification
- `overridden_by_id` (INTEGER, FK $\to$ `user.id`): Supervisor ID
- `created_at` (DATETIME): Generation timestamp

### `job`
- `id` (INTEGER, PK): Primary key
- `complaint_id` (INTEGER, FK $\to$ `complaint.id`): Addressed complaint
- `operator_id` (INTEGER, FK $\to$ `user.id`): Assigned operator
- `equipment_id` (INTEGER, FK $\to$ `equipment.id`): Allocated equipment
- `status` (VARCHAR(25)): `assigned` | `in_progress` | `completed` | `blocked` | `cancelled`
- `priority` (VARCHAR(15)): Job priority
- `notes` (TEXT): Operational instructions
- `completion_evidence_path` (VARCHAR(255)): Post-remediation photo
- `completion_notes` (TEXT): Operator closing notes
- `safety_authorized` (BOOLEAN): Whether atmospheric safety interlock passed
- `started_at`, `completed_at`, `created_at`, `updated_at` (DATETIME): Timestamps

### `sensor_reading`
- `id` (INTEGER, PK): Primary key
- `sensor_id` (VARCHAR(50)): Hardware identifier (`SN-SEN-01`)
- `location_label` (VARCHAR(255)): Monitored chamber location
- `job_id` (INTEGER, FK $\to$ `job.id`, NULLABLE): Linked operation
- `oxygen` (FLOAT): $O_2$ percentage volume
- `h2s` (FLOAT): $H_2S$ parts per million (ppm)
- `methane` (FLOAT): $CH_4$ percentage volume
- `temperature` (FLOAT): Ambient degrees Celsius
- `battery_pct` (FLOAT): Transmitter battery level
- `connected` (BOOLEAN): Telemetry link status
- `created_at` (DATETIME): Reading timestamp

### `alert`
- `id` (INTEGER, PK): Primary key
- `sensor_id` (VARCHAR(50)): Transmitter ID
- `job_id` (INTEGER, FK $\to$ `job.id`, NULLABLE): Linked job
- `severity` (VARCHAR(15)): `warning` | `critical`
- `parameter` (VARCHAR(30)): Monitored parameter
- `message` (VARCHAR(255)): Alert description
- `trigger_value` (FLOAT): Value that breached limit
- `threshold_value` (FLOAT): Breached threshold limit
- `acknowledged` (BOOLEAN): Acknowledged status
- `acknowledged_by_id` (INTEGER, FK $\to$ `user.id`, NULLABLE): User
- `acknowledged_at`, `created_at` (DATETIME): Timestamps

### `audit_event`
- `id` (INTEGER, PK): Primary key
- `user_id` (INTEGER, FK $\to$ `user.id`, NULLABLE): Actor
- `action` (VARCHAR(100), NOT NULL): Operation performed
- `entity` (VARCHAR(50), NOT NULL): Target entity
- `entity_id` (INTEGER): Entity primary key
- `details` (TEXT): Action parameters and context
- `ip_address` (VARCHAR(45)): Request IP address
- `created_at` (DATETIME): Timestamp
