# SafeSewer AI — REST API Specification

All protected endpoints require HTTP header: `Authorization: Bearer <JWT_TOKEN>`.

## 1. System & Authentication
- `GET /api/health` — Returns system status, database connection, and timestamp.
- `POST /api/auth/login` — Authenticates user via email and password; returns JWT token and profile object.
- `POST /api/auth/register` — Public resident registration; returns JWT token and resident profile.
- `GET /api/auth/me` — Returns current authenticated user profile.

## 2. Complaint Management
- `GET /api/complaints` — Lists accessible complaints. Query params: `search`, `category`, `status`, `urgency`, `page`, `limit`.
- `POST /api/complaints` — Submits a new complaint with title, description, category, urgency, location label, latitude, longitude. Automatically calculates initial priority.
- `GET /api/complaints/:id` — Retrieves complaint details, linked AI analysis, and priority recommendation history.
- `POST /api/complaints/:id/image` — Uploads inspection image (multipart/form-data), runs real ONNX model inference, saves `InspectionAnalysis`, and recalculates priority recommendation.
- `POST /api/complaints/:id/review-ai` — (Supervisor/Admin) Confirms or corrects AI predicted defect class with human notes.
- `POST /api/complaints/:id/override-priority` — (Supervisor/Admin) Overrides calculated priority; requires mandatory justification reason.
- `GET /api/uploads/:filename` — Secure authenticated file download endpoint. Enforces ownership and role privacy.

## 3. Maintenance Work Orders
- `GET /api/jobs` — Lists maintenance work orders. Query params: `status`, `priority`.
- `POST /api/jobs` — (Supervisor/Admin) Dispatches work order; requires complaintId, operatorId, equipmentId, priority.
- `PATCH /api/jobs/:id/status` — (Operator/Supervisor) Updates job status (`assigned` $\to$ `in_progress` $\to$ `completed` / `blocked`). Enforces atmospheric safety check on start and completion evidence on completion.
- `POST /api/jobs/:id/evidence` — (Operator) Uploads post-work photographic completion evidence.

## 4. Atmospheric Safety & Sensor Telemetry
- `GET /api/sensors/latest` — Returns latest sensor reading, safety state (`NORMAL`, `WARNING`, `UNSAFE`, `STALE_OFFLINE`), gas evaluations, and telemetry age.
- `GET /api/sensors/history` — Returns recent time-series gas telemetry for trend charting.
- `POST /api/sensors/simulate` — (Supervisor/Admin) Injects simulated atmospheric scenario (`normal`, `warning`, `hazard`, `disconnected`, `recovery`). Broadcasts via Socket.IO.
- `GET /api/alerts` — Lists active and acknowledged safety alerts.
- `POST /api/alerts/:id/acknowledge` — (Supervisor/Admin) Acknowledges an active safety alert.

## 5. Resources, Equipment & Reports
- `GET /api/equipment` — Lists equipment fleet assets and current availability status.
- `GET /api/users/operators` — Lists registered field operators.
- `GET /api/audit-events` — (Admin) Retrieves system audit trail logs.
- `GET /api/reports/summary` — Returns KPI analytics (resolution times, AI concurrence rate, defect distribution).
- `GET /api/reports/complaints.csv` — Downloads municipal complaints dataset in CSV format.
- `GET /api/reports/safety-audit.csv` — Downloads atmospheric safety incidents and compliance audit in CSV format.
- `GET /api/ai/samples` — Lists calibrated test benchmark images for student demonstration.
- `GET /api/ai/samples/:filename` — Serves sample demonstration images.
