# SafeSewer AI — College Evaluation & Viva Demonstration Guide

This guide is designed for a B.Tech Information Science student presenting SafeSewer AI to internal guides, external examiners, or during a project viva.

---

## 1. Demo Preparation (2 Minutes)
1. **Start the Backend:**
   ```bash
   cd /Users/hemanth/Desktop/SafeSewer-AI
   source backend/.venv/bin/activate
   python backend/seed.py --reset  # Resets database with fresh demo data
   python backend/wsgi.py          # Runs on http://127.0.0.1:5001
   ```
2. **Start the Frontend:**
   ```bash
   cd /Users/hemanth/Desktop/SafeSewer-AI/frontend
   npm run dev                    # Runs on http://localhost:5173
   ```
3. Open your browser to [http://localhost:5173](http://localhost:5173).

---

## 2. Live Viva Demonstration Script

### Step 1: Login & Role-Based Access Control
- Point out the **Demo Role Quick Switcher** buttons (`Admin`, `Supervisor`, `Operator`, `Resident`).
- Click **Admin** $\to$ click **Sign In**.
- Explain the role hierarchy: Citizens report incidents; Supervisors triage, review AI, and dispatch; Operators execute work orders with certified safety checks; Administrators govern audit logs.

### Step 2: Explain the Executive Dashboard
- Show the **database-backed KPI cards** (Total Complaints, In Progress, Completed Jobs, Active Alerts, Available Equipment).
- Point to the **Complaints by Priority Level** bar chart and the **Reported Geographic Locations** interactive OpenStreetMap.
- Show the live **Atmospheric Safety Monitor** widget displaying real-time simulated $O_2$, $H_2S$, and $CH_4$ levels.

### Step 3: Demonstrate Experimental Rule-Assisted Image Analysis (`Inspections` Tab)
- Navigate to **AI Inspections** from the sidebar.
- Click on the test benchmark chips under **Calibrated Test Benchmarks**:
  - Click **Structural Crack** $\to$ Observe inference finish in $<15\text{ms}$. Show the **100% Crack** finding, severity recommendation (HIGH), the Softmax probability chart, and explainable metrics (Edge Discontinuity, Crack Fissure Void).
  - Click **Chemical Corrosion** $\to$ Show **100% Corrosion** finding with Acid Pitting metrics.
  - Click **Sediment Deposit** $\to$ Show **100% Deposit** finding with Invert Silt Mound metrics.
  - Click **Clear Pipe** $\to$ Show **Normal Clear Pipe** finding.
- *Key Viva Talking Point:* Explain that this is running a real ONNX Runtime deep learning model (`SewerNet-Mobile-v1.0`), not a hardcoded stub or random response.

### Step 4: Submit a New Citizen Complaint (`Report Issue` Tab)
- Click **Report Issue**.
- Enter title: `Hazardous overflow near Central School`.
- Category: `Sewage Overflow`.
- Click on the map to pin exact GPS coordinates.
- Attach an inspection photo (or choose a sample).
- Submit $\to$ show the generated reference ID (`SS-00003`).

### Step 5: Transparent Prioritization & Human Review (`Complaints` Tab)
- Click **Complaints** $\to$ click **View** on the new complaint.
- Open the **Transparent Priority Recommendation** section:
  - Show the examiner the **Contributing Factors Table** explaining exactly how the 0-100 score was derived (Base Risk points + AI Defect points + Sensitive Landmark points).
- Click **Review Finding**: confirm the AI defect and type engineering notes.
- Click **Override Priority**: demonstrate overriding to CRITICAL with a mandatory recorded reason.

### Step 6: Dispatch & Atmospheric Safety Interlock (`Dispatch & Jobs` & `Safety Monitor`)
- Sign in as **Supervisor** (`supervisor@safesewer.local`).
- Under **Dispatch & Jobs**, assign the complaint to Operator Omar with an equipment asset.
- Now navigate to **Safety Monitor**:
  - Show the atmospheric gas gauges ($O_2: 20.8\%$, $H_2S: 1.5\text{ ppm}$, $CH_4: 0.12\%$).
  - Click **Critical Asphyxiation / Toxic Hazard** under the Simulator.
  - The hero banner instantly changes to `CRITICAL ATMOSPHERIC HAZARD: UNSAFE FOR ENTRY`.
  - An emergency safety alert is created.
- Switch to **Operator** account (`operator@safesewer.local`) $\to$ **My Work Orders**:
  - Click **Verify Atmospheric Safety & Begin Work** on the assigned job.
  - **Show the safety block!** The system rejects start with `409 Conflict: Gas readings exceed configured thresholds`.
- Return to **Safety Monitor** as supervisor $\to$ click **Atmospheric Recovery & Restoration**.
- Operator retries $\to$ **Safety Gate passes**, job transitions to `In Progress`.

### Step 7: Photographic Completion Evidence Gate
- While in `In Progress`, attempt to complete the job without an evidence photo:
  - Show that the **Mark Work Order Completed** button is disabled until evidence is provided.
- Upload completion evidence photo $\to$ click **Mark Work Order Completed**.
- Job closes and equipment is released back to available status.

### Step 8: Auditable Reports & Compliance Log (`Reports` & `Audit Trail`)
- Sign in as **Admin** $\to$ click **Analytics & Reports**.
- Show the **AI/Human Agreement Rate** and average resolution time metrics.
- Click **Export Complaints CSV** and **Export Safety Audit CSV** to demonstrate downloadable spreadsheets.
- Open the **Audit Trail** to show every action (logins, safety blocks, priority overrides, job state changes) is logged with timestamp and user.
