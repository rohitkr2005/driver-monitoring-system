# SafeDriveVisionAI

**SafeDriveVisionAI** is a full-stack, Python-powered driver monitoring platform combining edge computer vision (`OpenCV`, `MediaPipe`, `YOLOv8`) with a modern multi-page **FastAPI + Jinja2** website, fleet command dashboard, and PostgreSQL/SQLite persistence — ready for **Vercel** deployment.

## Pages Included
- **`/` — Home Page**: Landing page with interactive AI telemetry HUD preview, feature overview, architecture pipeline, and CTAs.
- **`/login` — Sign In**: Split-screen authentication page with password toggle and real server/database error messages.
- **`/signup` — Create Account**: Account creation with live password strength meter, validation, and automatic dashboard sign-in.
- **`/contact` — Contact Support**: Interactive contact form saved to the database (`contact_messages`) plus FAQ accordion.
- **`/privacy` — Privacy Policy**: Tailored privacy documentation covering edge-first local video processing and data security.
- **`/dashboard` — Command Dashboard (Login Required)**: Server-side protected fleet portal with:
  - KPI metrics & **Chart.js** 7-day trend and alert-type breakdown charts
  - Full **Vehicles** CRUD (Add, Edit, Search, Filter, Delete)
  - Live **Alerts** feed with auto-refresh (5s), filters, Acknowledge, Delete, **Simulate Alert**, and **CSV Export**
  - Contact **Messages** inbox with status tracking (`new` / `read` / `resolved`)
  - **AI Setup** guide with copy-ready endpoint URL and camera run command

---

## Why the Old Version Was Failing
1. **Render backend timeout**: The old Streamlit dashboard used `timeout=10` while Render's free backend slept (verified timing out beyond 20s) and swallowed exceptions into a generic `"Signup Failed ❌"` message.
2. **Database connection issues**: `.env` was never loaded (`python-dotenv` wasn't imported), `DATABASE_URL` used Render's **internal-only** hostname (`dpg-...-a` without `.render.com`), and `vehicle.py` leaked a DB session on every request instead of closing it via `yield` / `finally`.
3. **Auth & security bugs**: Credentials were sent in URL query params, `/login` issued no real session/token, dashboard API routes were completely unprotected, and `passlib` was incompatible with `bcrypt 5.0.0`.
4. **AI module bugs (`ai_module/driver_ai.py`)**:
   - Crashed with `mediapipe 0.10.33` because `mp.solutions` was removed (now supports both `solutions` and `tasks` APIs!).
   - Head tilt angle used `arctan2(dy, dx)` (`~90°` when upright!), triggering on every frame — fixed to `arctan2(dx, dy)`.
   - Relative `alert.mp3` path, hardcoded localhost URL, blocking HTTP POST with no timeout, and single global cooldown suppressing critical alerts.

---

## Run Locally (Virtual Environment Only)

```powershell
# 1. Start the SafeDriveVisionAI web app + API (uses SQLite if USE_SQLITE=true)
$env:USE_SQLITE="true"
.\venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

Open **http://127.0.0.1:8000** in your browser!  
Interactive API docs are at **http://127.0.0.1:8000/docs**.

### Run the Edge AI Camera Module (separate terminal)
```powershell
$env:ALERT_API_URL="http://127.0.0.1:8000/api/alert"
$env:VEHICLE_ID="RJ14AB1234"
.\venv\Scripts\python.exe ai_module/driver_ai.py
```

If you are setting up a fresh machine for the AI camera module:
```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-ai.txt
```

---

## Switching from Render to Vercel

1. **Create an external PostgreSQL database** (Vercel does not persist local SQLite files across cold starts):
   - In Vercel Dashboard → **Storage** → add **Neon Postgres** (recommended free tier) or use **Supabase** / your **Render *External* Database URL** (ends with `.render.com`).
2. **Import your GitHub repository on Vercel**:
   - Go to [vercel.com/new](https://vercel.com/new) and select `https://github.com/rohitkr2005/driver-monitoring-system`.
   - Vercel automatically detects **FastAPI** via `main.py`, `requirements.txt`, and `vercel.json`.
3. **Set Environment Variables** in Vercel Project Settings → Environment Variables:
   - `DATABASE_URL` = your **external** PostgreSQL connection string
   - `SESSION_SECRET` = strong random hex string (`python -c "import secrets; print(secrets.token_hex(32))"`)
   - `INGEST_API_KEY` = optional secret key for `ai_module/driver_ai.py`
4. **Deploy!** Vercel builds cleanly using only the lightweight web dependencies in `requirements.txt` (desktop AI packages live separately in `requirements-ai.txt`).
5. **Point your camera module to Vercel**:
   ```powershell
   $env:ALERT_API_URL="https://YOUR-PROJECT.vercel.app/api/alert"
   $env:VEHICLE_ID="RJ14AB1234"
   .\venv\Scripts\python.exe ai_module/driver_ai.py
   ```
