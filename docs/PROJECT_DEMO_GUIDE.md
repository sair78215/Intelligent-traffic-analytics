# Five-Minute Final-Year Project Demonstration Guide

Use this exact sequence when presenting **Intelligent Traffic Analytics System (`TrafficLens AI`)** to examiners and faculty reviewers.

## Before You Start
1. Start the server from the project root:
   ```powershell
   .\venv\Scripts\python.exe -m uvicorn app:app --reload
   ```
2. Wait ~45 seconds for EasyOCR and YOLOv8s OpenVINO to finish loading.
3. Open **http://127.0.0.1:8000** at **1366 × 768** (recommended laptop/projector resolution).

## Recommended 5-Minute Walkthrough

### 0:00 – 0:45 | Problem & First Impression (Login Page)
- Highlight the **split-screen login**: authentic urban traffic frame with minimal demonstration detection overlays, clean product title, and enterprise security posture (no public registration, server-determined roles, no exposed default password).
- Sign in as an authorized **Administrator** (or **Traffic Operator**).

### 0:45 – 1:30 | Operational Overview (Dashboard)
- Show the **4 verified KPI cards** (Total Vehicles, Estimated Average Speed, Potential Violations, Videos Analyzed), **Vehicle Distribution** doughnut chart, **Traffic Activity** trend, **Recent Alerts**, and **Recent Analyses** table.
- Note that every number is computed strictly from SQLite records — zero mocked statistics.

### 1:30 – 2:30 | End-to-End Computer Vision Pipeline (New Analysis)
- Click **New Analysis**.
- Walk through the 4-step wizard: **Upload** (drag-and-drop preview with real resolution/duration/size) → **Configure** (speed limit, flow direction, regional plate profile, optional collapsible ROI/counting line JSON) → **Analyze** (live backend progress polling) → **Complete**.

### 2:30 – 3:30 | Signature Screen (Analysis Results)
- Play the **Annotated AI Video**, toggle between **Processed** and **Original** footage, and adjust playback speed (`0.5x–2x`).
- Point out **true BGR color coding**: emerald cars, orange motorcycles, sky-blue trucks, red reserved strictly for violations.
- Briefly open **Overview**, **Vehicle Analytics**, **Alerts**, **Number Plates**, **Violations**, and **Technical Details** (examiners love seeing the verified model/tracker/frame skip specs!).

### 3:30 – 4:15 | Analytics, Review & Exports
- Open **Traffic Analytics** to show multi-chart comparisons (category bars, entry/exit, alert categories, congestion distribution).
- Open **Violations & Review** to highlight the academic simulation disclaimer and human-in-the-loop evidence review workflow (`frame.jpg`, `vehicle.jpg`, `plate.jpg`, `metadata.json`).
- Open **Reports** to demonstrate CSV report and MP4 export downloads.

### 4:15 – 5:00 | Administration, Security & Academic Summary
- Show **User Management** (admin-provisioned accounts + deactivate instead of destructive delete), **Detection Logs**, and **System Health** (real backend telemetry).
- Close on **About Project**: clean workflow diagram, verified stack, honest limitations (uncalibrated speed without BEV homography, CPU inference latency, optional dedicated plate detector), and future enhancements.
