# Set up FlowPilot Hybrid

The release includes the Flask and React source, dependency manifests, test suites, synthetic datasets and trained models. Extract the ZIP and open a terminal in the folder containing `README.md`. The verified local runtime is Python 3.13 and Node 24.

## macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
[ -f .env ] || cp .env.example .env
[ -f frontend/.env.local ] || cp frontend/.env.example frontend/.env.local
.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Paste the generated value into `JWT_SECRET_KEY` in your private root `.env`. Use `AI_MODE=gemini_disabled` for a completely offline demonstration. For optional fallback use `AI_MODE=hybrid` with your own `GEMINI_API_KEY`. Keep keys in the backend environment.

```bash
.venv/bin/flask --app backend.app init-db
.venv/bin/flask --app backend.app upgrade-hybrid
.venv/bin/flask --app backend.app train-priority --reuse
DEMO_SEED=true .venv/bin/flask --app backend.app seed-demo
```

In separate terminals at the same project root, run the following services.

```bash
.venv/bin/flask --app backend.app run --port 5001
```

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

```bash
.venv/bin/flask --app backend.app worker
```

The worker is needed for workflows with Delay nodes. Open [FlowPilot](http://127.0.0.1:5173/) when the frontend and API are running.

## Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path frontend/.env.local)) { Copy-Item frontend/.env.example frontend/.env.local }
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Add the generated secret and optional Gemini settings in `.env`, then initialize the project.

```powershell
.\.venv\Scripts\flask.exe --app backend.app init-db
.\.venv\Scripts\flask.exe --app backend.app upgrade-hybrid
.\.venv\Scripts\flask.exe --app backend.app train-priority --reuse
$env:DEMO_SEED = "true"
.\.venv\Scripts\flask.exe --app backend.app seed-demo
```

Open separate terminals at the project root for Flask, Vite, and the optional delay worker.

```powershell
.\.venv\Scripts\flask.exe --app backend.app run --port 5001
```

```powershell
npm --prefix frontend run dev -- --host 127.0.0.1
```

```powershell
.\.venv\Scripts\flask.exe --app backend.app worker
```

## Upgrade an existing installation

Take a database backup first. Preserve the real `.env` and existing SQLite file, or keep `DATABASE_URL` pointed to the existing database. Apply `upgrade-hybrid`, optionally register the newly included priority model with `train-priority --reuse`, and restart the API and delay worker. Existing published workflow snapshots and submitted records remain intact.

## First walkthrough

1. Sign in as `admin@flowpilot.test` with `FlowPilot-demo-2026`.
2. Open **AI Builder** and enter “Create a student leave workflow. Faculty approves leaves up to three days and HOD approval is required for longer leaves.”
3. Select **Generate workflow**. Inspect the local source and extracted fields. Open the draft in the editor, validate, and publish.
4. Sign in as `student@flowpilot.test` with the same demo password. Submit the published form. Sign in as faculty at `faculty@flowpilot.test`; for a longer leave, sign in as HOD at `hod@flowpilot.test` after the faculty decision.
5. Open **AI & ML Intelligence** as administrator to see the recorded request and actual model metrics. Open **Assistant** and ask which applications are incomplete.

See [FlowPilot operating guide](USER_GUIDE.md) for the full role walkthrough and [model training](MODEL_TRAINING.md) for model regeneration.
