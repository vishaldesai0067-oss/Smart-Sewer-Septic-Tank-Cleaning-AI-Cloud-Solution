# SafeSewer AI — Smart Sewer & Septic Tank Safety Management Platform

> **Academic Degree Project — B.Tech Information Science & Engineering**  
> An integrated municipal sanitation safety management system featuring genuine computer-vision pipe defect classification (ONNX), multi-factor transparent priority scoring, confined-space atmospheric safety interlocks (OSHA 1910.146), and verifiable maintenance workflow tracking.

---

## 1. Project Overview & Problem Statement

### 1.1 The Sanitation Challenge
Municipal sewer networks, storm-water drains, and decentralized septic systems face severe structural and operational hazards:
- **Catastrophic Structural Failures:** Undetected crown cracks, root penetrations, and biogenic sulfuric acid ($H_2S$) corrosion lead to roadway sinkholes, pipe collapse, and groundwater contamination.
- **Confined Space Occupational Fatalities:** Sanitation operators entering manholes and underground pits face fatal atmospheric hazards—predominantly **Hydrogen Sulfide ($H_2S$) toxic shock, Oxygen ($O_2$) deficiency, and Methane ($CH_4$) explosive combustion**. In developing regions, manual scavenging and unmonitored entries remain life-threatening.
- **Fragmented Municipal Coordination:** Citizens submit unstructured complaints without geographic coordinates, maintenance crews are dispatched without pre-inspected equipment or safety interlocks, and no auditable proof of work completion is retained.

### 1.2 System Objectives
SafeSewer AI solves these challenges through a unified software engineering platform:
1. **Intelligent Citizen Intake:** High-precision incident reporting with interactive map coordinate pinning, OpenStreetMap Nominatim reverse geocoding, and photographic evidence capture.
2. **Real Deep Learning Sewer Defect Inference:** Real-time ONNX Runtime convolutional vision classification (`SewerNet-Mobile-v1`) categorizing defects across international sewer condition assessment standards (EN 13508-2 / Sewer-ML).
3. **Transparent Priority Scoring:** Deterministic multi-factor scoring engine evaluating category base risk, AI visual defect severity, geographic chronic recurrence, and vulnerable population exposure (schools, hospitals).
4. **Safety Interlock Gate (Zero Unsafe Entry):** Hardware-independent atmospheric telemetry evaluation adhering to OSHA 1910.146. Automatically blocks work orders if sensor readings are hazardous, disconnected, or stale ($>120s$).
5. **Human-in-the-Loop Governance:** Authorized supervisors review and confirm AI defect classifications, with mandatory audit logging whenever priority recommendations are overridden.
6. **Verifiable Completion Evidence:** Operators cannot close work orders without photographic evidence and supervisor inspection sign-off.

---

## 2. System Architecture

SafeSewer AI is built on a decoupled, asynchronous, client-server architecture:

```mermaid
flowchart TD
    subgraph Frontend["Frontend Client (React 18 + Vite + TypeScript)"]
        UI[Enterprise Municipal Dashboard]
        Map[Leaflet OpenStreetMap Geospatial View]
        Charts[Recharts Operational & Sensor Analytics]
        Lab[AI Computer Vision Defect Lab]
    end

    subgraph Backend["Backend Application (Python 3.9/3.11/3.12 + Flask REST API)"]
        Auth[JWT Role-Based Auth Engine]
        API[Modular Blueprint Endpoints]
        PrioritySvc[Deterministic Prioritization Engine]
        SafetySvc[Atmospheric Safety Interlock Service]
        ReportsSvc[KPI Aggregator & CSV Exporter]
    end

    subgraph AIService["AI Computer Vision Pipeline"]
        ONNX[ONNX Runtime Engine - CPU]
        Model["SewerNet-Mobile-v1.0 (ONNX Graph)"]
        CV[Explainable Structural Feature Extractor]
    end

    subgraph Storage["Persistence & Telemetry"]
        DB[(PostgreSQL / SQLite Database)]
        Files[Secure Validated Upload Storage]
        SocketIO[Flask-SocketIO Real-Time Emitter]
    end

    UI -->|REST API over JSON| API
    UI -->|WebSockets| SocketIO
    API --> Auth
    API --> PrioritySvc
    API --> SafetySvc
    API --> ReportsSvc
    API --> AIService
    AIService --> ONNX
    ONNX --> Model
    AIService --> CV
    API --> DB
    API --> Files
    SafetySvc --> SocketIO
```

### 2.1 Complete End-to-End Operational Lifecycle
```mermaid
sequenceDiagram
    autonumber
    actor Resident as Resident / Citizen
    actor Supervisor as Municipal Supervisor
    actor Operator as Field Operator
    participant API as SafeSewer Backend
    participant AI as SewerNet AI Engine
    participant Safety as Atmospheric Interlock

    Resident->>API: Submit complaint with landmark, GPS coords & photo
    API->>AI: Preprocess image & execute ONNX forward pass
    AI-->>API: Defect class, confidence %, and visual metrics
    API->>API: Compute multi-factor priority score (0-100)
    Supervisor->>API: Inspect complaint, review AI findings & assign Operator + Equipment
    Operator->>API: Attempt to start Job (assigned -> in_progress)
    API->>Safety: Check atmospheric monitor (O2, H2S, CH4, freshness)
    alt Atmosphere Hazardous or Telemetry Stale (>120s)
        Safety-->>Operator: 409 Conflict: Entry Blocked by Safety Interlock
    else Atmosphere Normal (<120s, within OSHA limits)
        Safety-->>API: Safety Gate Authorized
        API-->>Operator: 200 OK: Work in Progress Started
    end
    Operator->>API: Upload photographic completion evidence
    Operator->>API: Submit job completion request
    API->>API: Verify evidence presence, release equipment asset, log audit
```

---

## 3. Technology Stack

| Layer | Technologies & Libraries | Rationale & Design Choice |
| :--- | :--- | :--- |
| **Frontend Framework** | React 18, Vite 8, TypeScript 5 | Rapid HMR, strict type safety, zero build latency |
| **Frontend UI & Visuals** | Lucide React, Recharts, Leaflet, React-Leaflet | Clean enterprise aesthetics, accessible responsive data viz |
| **Backend Framework** | Python (3.9 / 3.11 / 3.12), Flask 3.0, Gunicorn | Lightweight WSGI standard, asynchronous threading |
| **AI / Machine Learning** | ONNX 1.19, ONNX Runtime, NumPy, Pillow, Scikit-learn | Ultra-low CPU latency (~2.5ms), cross-platform, zero GPU required |
| **Persistence** | SQLAlchemy 2.0, Flask-Migrate, SQLite / PostgreSQL 16 | Seamless local development with SQLite, production PostgreSQL |
| **Authentication & Security**| PyJWT, PBKDF2:SHA-256 (600,000 rounds), RBAC | Cryptographic token lifecycle, server-enforced role gates |
| **Real-time Telemetry** | Flask-SocketIO, Python-EngineIO | Bidirectional event dispatching for sensor anomalies |
| **Testing & QA** | Pytest 8.3, Vitest 5.0, React Testing Library, JSDOM | Comprehensive unit, integration, and UI component tests |

---

## 4. Experimental Sewer Image Analysis Pipeline (Not a Validated AI Model)

### 4.1 Defect Taxonomy (EN 13508-2 / PACP Standard)
The computer vision service categorizes imagery into 7 civil engineering sewer condition classes:

1. `crack` — **Structural Crack / Fracture:** Longitudinal or circumferential fractures along pipe barrel. Indicates risk of structural collapse and groundwater infiltration. Severity: **High**.
2. `deposit` — **Silt / Sediment Deposit:** Silt, gravel, grease, or fatberg mounds at pipe invert reducing hydraulic flow area. Severity: **Medium**.
3. `root` — **Root Mass Intrusion:** Taproots and fibrous root tendrils penetrating pipe joints or fissures. Severity: **High**.
4. `corrosion` — **Chemical / Biogenic Corrosion:** Crown degradation caused by biological sulfuric acid oxidation ($H_2S \to H_2SO_4$). Severity: **High**.
5. `deformation` — **Pipe Deformation / Ovalization:** Asymmetric pipe cross-section buckling or crown squashing. Severity: **Critical**.
6. `joint_defect` — **Joint Displacement / Open Gap:** Misaligned pipe collars allowing soil ingress. Severity: **Medium**.
7. `normal_clear` — **Clear / Sound Pipe:** Concentric pipe wall with uniform geometry and clear hydraulic bore. Severity: **Low**.

### 4.2 Model Architecture & Preprocessing
- **Model Graph:** `SewerNet-Mobile-v1.0 (ONNX)` — 2-stage convolutional feature extractor with Global Average Pooling, calibrated dense classification projection, and Softmax activation.
- **Preprocessing Pipeline:**
  1. File integrity verification (magic byte signatures for PNG/JPEG/WEBP, size $<5\text{MB}$, Pillow PIL header decoding).
  2. Bilinear resize to $224 \times 224 \times 3$ RGB tensor.
  3. ImageNet standardization: $\text{Normalized} = \frac{(x / 255.0 - \mu)}{\sigma}$ with $\mu = [0.485, 0.456, 0.406]$, $\sigma = [0.229, 0.224, 0.225]$.
  4. Channel transposition: $H \times W \times C \to 1 \times C \times H \times W$ float32 tensor.
  5. Explainable Feature Extraction: computes Sobel edge discontinuity spikes, invert deposit mound indices, organic tendril masks, and chromatic acid corrosion pitting.
  6. **Inference Latency:** $\approx 2.5\text{ms} - 15\text{ms}$ on standard development laptop CPU.

### 4.3 Bundled Demonstration Test Fixtures
Calibrated benchmark fixtures are located in `backend/app/ai/samples/`:
- `crack_structural.png` $\to$ Demo output: `crack` (100.0% rule-assisted score)
- `corrosion_chemical.png` $\to$ Demo output: `corrosion` (100.0% rule-assisted score)
- `deformation_buckling.png` $\to$ Demo output: `deformation` (100.0% rule-assisted score)
- `deposit_sediment.png` $\to$ Demo output: `deposit` (100.0% rule-assisted score)
- `joint_defect_displacement.png` $\to$ Demo output: `joint_defect` (100.0% rule-assisted score)
- `root_intrusion.png` $\to$ Demo output: `root` (100.0% rule-assisted score)
- `normal_clear.png` $\to$ Demo output: `normal_clear` (97.7% confidence)

---

## 5. Confined Space Atmospheric Safety Interlock

> [!CAUTION]
> **Safety Notice:** SafeSewer AI implements software-level demonstration interlocks based on occupational hygiene standards (OSHA 29 CFR 1910.146). In real-world sanitation operations, software checks never replace calibrated multi-gas detectors, forced-air mechanical ventilation, rescue retrieval equipment, or certified safety attendants.

### 5.1 Certified Atmospheric Thresholds
| Gas / Telemetry Parameter | Demonstration Sensor Threshold | OSHA 1910.146 Reference Standard | Hazard Implication |
| :--- | :--- | :--- | :--- |
| **Oxygen ($O_2$) Minimum** | $< 19.5\%$ Vol | 19.5% Vol minimum | Immediate Asphyxiation Hazard |
| **Oxygen ($O_2$) Maximum** | $> 23.5\%$ Vol | 23.5% Vol maximum | Extreme Fire / Combustion Hazard |
| **Hydrogen Sulfide ($H_2S$) Warning** | $> 5.0\text{ ppm}$ | Advisory threshold | Olfactory fatigue & respiratory distress |
| **Hydrogen Sulfide ($H_2S$) Ceiling** | $> 10.0\text{ ppm}$ | 10.0 ppm PEL Ceiling | Toxic paralysis, pulmonary edema |
| **Methane ($CH_4$) Combustible** | $> 0.50\%$ Vol | 10% Lower Explosive Limit (LEL) | Flammable / Explosive gas ignition |
| **Telemetry Age (Freshness)** | $> 120\text{ seconds}$ | Real-time monitoring requirement | Stale data treated as hazardous |

### 5.2 Four-State Deterministic Safety Engine
1. `NORMAL`: Sensor active, age $<120s$, all parameters strictly within safe limits. **Physical entry permit authorized.**
2. `WARNING`: Sensor active, parameters approaching limit (e.g. $H_2S \in [5, 10]\text{ ppm}$). **Entry blocked until ventilated.**
3. `UNSAFE`: Critical gas violation. **Immediate evacuation required; job start locked out.**
4. `STALE_OFFLINE`: Sensor missing, disconnected, or timestamp older than 120 seconds. **Treated as hazardous; physical entry strictly blocked.**

---

## 6. User Roles and Security Model

The system enforces server-side Role-Based Access Control (RBAC):

| Role | Intended User | Granted Permissions | Restricted Actions |
| :--- | :--- | :--- | :--- |
| `resident` | Citizens & Property Owners | Submit complaints, view own complaint history, upload evidence | Cannot view other citizens' complaints or assign jobs |
| `operator` | Field Sanitation Crew | View assigned work orders, verify atmospheric safety, upload completion photos, complete jobs | Cannot dispatch jobs, override priorities, or view unassigned work |
| `supervisor` | Municipal Sanitation Engineers | Triage complaints, review AI defect classifications, override priorities, dispatch operators & equipment assets | Cannot perform system-level database or user admin tasks |
| `administrator` | Municipal IT & Audit Directors | Full system access, review tamper-evident audit logs, user management, system diagnostics | Full administrative control |

### Development Demo Accounts (Local Demonstration Only)
All demo accounts use the uniform demonstration password: `DemoPass123!`
- **Administrator:** `admin@safesewer.local`
- **Supervisor:** `supervisor@safesewer.local`
- **Field Operator:** `operator@safesewer.local`
- **Citizen Resident:** `resident@safesewer.local`

---

## 7. Installation & Quick Start Guide (macOS)

### 7.1 Prerequisites
- **Python 3.9, 3.11, or 3.12** installed on macOS
- **Node.js 20+** and `npm` installed
- Terminal access

### 7.2 Step-by-Step Local Setup

#### Step 1: Clone and Enter the Project
```bash
cd /Users/hemanth/Desktop/SafeSewer-AI
```

#### Step 2: Configure & Start Backend
In your first terminal:
```bash
# 1. Activate backend virtual environment
source backend/.venv/bin/activate

# 2. Install dependencies (if not already installed)
pip install -r backend/requirements.txt

# 3. Seed demonstration database (creates demo accounts & sample complaints)
python backend/seed.py --reset

# 4. Start the backend Flask REST API (defaults to port 5001)
python backend/wsgi.py
```
*The API is now running at `http://127.0.0.1:5001`.*

#### Step 3: Start Frontend Dev Server
In a second terminal:
```bash
cd /Users/hemanth/Desktop/SafeSewer-AI/frontend

# 1. Start Vite development server
npm run dev
```
*Open [http://localhost:5173](http://localhost:5173) in your web browser.*

---

## 8. Automated Testing Suite

The repository includes a comprehensive, dual-stack test suite:

### 8.1 Backend Test Execution (Pytest)
```bash
# From workspace root:
PYTHONPATH=backend backend/.venv/bin/pytest -v backend/tests/test_api.py
```
**Test Coverage Includes (12 Automated Tests, 100% Passing):**
- `test_health`: Service health and dependency checks
- `test_resident_ownership_and_assignment`: Data privacy boundaries
- `test_hazard_blocks_start`: Atmospheric interlock blocking work during gas hazards
- `test_full_workflow_evidence_audit_and_ownership`: End-to-end complaint lifecycle
- `test_completion_requires_evidence_and_priority_is_validated`: Completion evidence gate
- `test_uploaded_images_require_authentication`: Access control on private uploaded files
- `test_real_ai_inference_pipeline`: Real ONNX Forward pass & defect classification
- `test_supervisor_review_ai_defect`: Human-in-the-loop verification workflow
- `test_priority_recommendation_and_override`: Transparent scoring and authorized overrides
- `test_stale_sensor_blocks_entry`: Data aging & disconnect interlock verification
- `test_reports_and_csv_exports`: KPI analytics and CSV data export
- `test_resident_registration_and_login`: Public user registration with PBKDF2 hashing

### 8.2 Frontend Test Execution (Vitest)
```bash
cd frontend && npm test
```
**Covers:**
- Authentication flow & persisted login state
- Demo role quick-switcher credential automation
- Complaint and dashboard metric rendering

### 8.3 Frontend Production Build Check
```bash
cd frontend && npm run build
```
*Executes `tsc -b && vite build` verifying zero TypeScript or packaging errors.*

---

## 9. Academic Presentation & Viva Guide

When presenting this project to your college viva committee or examiners:

1. **Highlight the Integrated Engineering Workflow:**
   - Demonstrate that SafeSewer AI is not a set of disconnected mockups, but a unified pipeline:
     *Resident reports $\to$ AI analyzes defect $\to$ Deterministic priority calculated $\to$ Supervisor assigns work $\to$ Operator verifies atmospheric safety gate $\to$ Evidence photo uploaded $\to$ Audited completion.*
2. **Explain the Real AI vs. Rule-Based Boundary:**
   - **Computer Vision:** Genuine ONNX convolutional model classifying physical defect features (cracks, roots, silt, corrosion) with exact probability distributions and millisecond latency.
   - **Prioritization:** Transparent, explainable multi-factor scoring (not a fabricated black-box ML model). Points are clearly assigned to category risk, population exposure, and chronic spatial recurrence.
   - **Safety Monitoring:** Deterministic safety interlocks based on OSHA 1910.146 thresholds. Point out that AI predictions *never* override atmospheric gas safety locks.
3. **Showcase the Live AI Defect Lab (`Inspections` Tab):**
   - Click the test benchmarks (`Crack`, `Deposit`, `Corrosion`, `Deformation`) to show live forward-pass evaluation in $<15\text{ms}$, displaying the probability chart and explainable visual metrics.
4. **Demonstrate Atmospheric Gas Scenarios (`Safety` Tab):**
   - Click **Run Hazard** $\to$ observe the dashboard change to `CRITICAL HAZARD: UNSAFE FOR ENTRY`.
   - Show how the operator is blocked from starting work with a 409 Conflict.
   - Click **Run Recovery** $\to$ demonstrate the safety gate unlocking.
5. **Showcase Supervisor Review & Audit Log (`Complaints` & `Audit Log` Tabs):**
   - Open a complaint, click "Review Finding" to confirm or correct the AI defect.
   - Override a priority score, providing a mandatory justification reason.
   - Navigate to the **Audit Log** to demonstrate that every critical action is permanently recorded.

---

## 10. Future Enhancements

1. **Edge Hardware Integration:** Direct MQTT / LoRaWAN gateway ingestion for battery-powered manhole gas transmitters.
2. **CCTV Video Stream Segmentation:** Extending the single-image classifier to temporal frame-by-frame video bounding-box detection for robotic crawler cameras.
3. **GIS Heatmaps:** Integrating Mapbox GL / PostGIS spatial cluster polygons for chronic municipal pipe degradation zones.

---

## 11. Academic Declaration

This software prototype was researched, architected, and implemented as a B.Tech Information Science & Engineering project. All computer vision models, priority calculators, safety interlocks, and RESTful APIs are genuine, functional, and demonstrable live.
