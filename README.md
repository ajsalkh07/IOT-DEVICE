# HeaLU — IoT-Based Smart Health Monitoring Platform

**Tagline:** *Stay Connected. Stay Protected.*

HeaLU is a full-stack Django + SQLite + Chart.js + Lucide web application prototype demonstrating an IoT-powered personal health monitoring, emergency detection, AI wellness insights, and caregiver monitoring platform.

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

## Demo Accounts

- **Patient + Caregiver:** `arjun` / `healu2026`
- **Caregiver Portal:** `priya` / `healu2026`
- **Monitored Senior:** `ramesh` / `healu2026`

## Modules & Architecture

- `accounts/` — Registration, login, logout, password recovery interface, `UserProfile`, `EmergencyContact`, `CaregiverRelationship`, and Settings.
- `monitoring/` — `IoTDevice`, `HealthReading`, `DailyHealthReport`, Dashboard, Live Monitoring (`SensorDataProvider`), Health Analysis + ReportLab PDF export, AI Insights (`GEMINI_API_KEY` optional with Demo Mode fallback), and ESP32 API endpoint (`POST /api/esp32/ingest/`).
- `alerts/` — `EmergencyEvent`, `Notification`, Emergency Detection & SOS simulation, Notification Centre.
- `caregiver/` — Role-based Caregiver Dashboard and linked individual inspection.
