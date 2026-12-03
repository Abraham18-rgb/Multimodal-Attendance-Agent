# Multimodal Attendance Agent

A local Flask + SQLite prototype for student registration, consent-based face enrollment, face attendance, manual attendance, attendance reports, basic analytics, optional voice-feature experiments, operational session signals, and optional parent SMS alerts.

## 1. Setup (Windows PowerShell)

```powershell
cd path\to\Multimodal-Attendance-Agent
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open http://127.0.0.1:5000. Allow camera access in the browser and ensure the computer camera is available.

## 2. Existing data safety

The application uses `database/attendance.db` and `private_data/`. Database setup uses additive migrations only; it does not reset existing student or attendance rows. Keep backups of both folders. Do not upload `.env`, the database, or biometric samples to a public repository.

## 3. Main capabilities

- Student registration with student and parent/guardian mobile numbers.
- Face enrollment only when the consent checkbox is accepted.
- LBPH face recognition and duplicate-safe attendance for a given student/date.
- Manual attendance, present/absent overview, CSV export, and date/search/status filters.
- Attendance analytics based on dates with at least one attendance record (used as evidence of a class session).
- Operational engagement/session signals via `/api/engagement`; scores are optional human-entered/experimental signals, not automated claims about attention or emotion.
- Voice enrollment/verification scripts are experimental and are not used to mark attendance.
- Optional parent absence SMS via Twilio, only after parent SMS consent and an explicit API request.

## 4. Optional SMS setup

Create a Twilio account and configure `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER` in `.env`. Restart the app. SMS remains disabled if any value is missing. During student registration, select the parent/guardian SMS consent checkbox. To send an absence alert for one student, send an explicit POST request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/notifications/absence/1 -ContentType 'application/json' -Body '{"date":"2026-12-03"}'
```

Replace `1` with the student's database ID and use the class date. The endpoint refuses to send if the student is marked present or parent SMS consent is absent. Provider fees, sender verification, and regional messaging rules may apply.

## 5. Useful API endpoints

- `GET /api/health`
- `GET /api/dashboard-stats`
- `GET /api/students`
- `POST /api/students`
- `DELETE /api/students/<id>`
- `GET /api/attendance/overview?date=YYYY-MM-DD`
- `GET /api/reports/attendance`
- `GET /api/reports/attendance/export`
- `GET /api/analytics/attendance`
- `POST /api/engagement` with `{ "student_id": 1, "score": 75, "signal_type": "manual" }`
- `GET /api/engagement/<student_id>`

## 6. Important limitations

- LBPH face recognition is a classroom prototype, not a secure identity system. Lighting, camera quality, pose, and similar-looking faces affect results. Staff should review records and provide a manual correction process.
- Voice matching uses simple MFCC/cosine similarity and is experimental; do not use it as sole authentication or attendance evidence.
- Engagement scores are operational heuristics only. They must not be treated as psychological, emotional, or academic assessments.
- SMS delivery cannot be tested without valid Twilio credentials and an approved sender. Never commit secrets.
- Run behind a production WSGI server with HTTPS, authentication/authorization, backups, and appropriate privacy/consent procedures before real institutional deployment. The built-in Flask debug server is for local development only.
