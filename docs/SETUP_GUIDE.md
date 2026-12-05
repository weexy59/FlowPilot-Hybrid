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

Paste the generated value into `JWT_SECRET_KEY` in your private root `.env`. Use `AI_MODE=groq_disabled` for a completely offline demonstration. For optional fallback use `AI_MODE=hybrid` with your own `GROQ_API_KEY`. Keep keys in the backend environment.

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

Add the generated secret and optional Groq settings in `.env`, then initialize the project.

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

## Production rollout

1. In a trusted PostgreSQL session, confirm the existing schema and review account counts, roles, departments, and approval assignments before deploying. Use your normal database backup or snapshot procedure. The role column already stores a non-null string and accepts `HOD`. This release requires no DDL or data backfill.

   ```sql
   BEGIN READ ONLY;
   SELECT column_name, data_type, character_maximum_length, is_nullable
   FROM information_schema.columns
   WHERE table_schema = current_schema() AND table_name = 'user'
     AND column_name IN ('id', 'role', 'department', 'active');

   SELECT role, department, active, count(*)
   FROM "user" GROUP BY role, department, active ORDER BY role, department;

   SELECT assigned_role, assigned_department, decision, count(*)
   FROM approval GROUP BY assigned_role, assigned_department, decision;
   ROLLBACK;
   ```

2. In **Render Dashboard → existing Flask web service → Environment → Environment Variables**, add `GROQ_API_KEY` with your private Groq key and `GROQ_MODEL=openai/gpt-oss-120b`. Choose **Save only** to stage the values before deploying the branch. Keep the existing `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, and other production settings. The default `AI_MODE=hybrid` uses Groq where fallback applies. Explicit offline modes keep provider calls disabled. [Render environment variables](https://render.com/docs/configure-environment-variables)
3. Verify the release on staging first using a separate database or an authorized restored copy. Deploy the Render backend with the existing build command and `sh backend/start-production.sh`. Deploy the Vercel frontend from the same commit. Set Vercel’s existing `VITE_API_URL` to the HTTPS Render API origin followed by `/api`. Verify the Vercel origin appears in the backend’s `CORS_ORIGINS`. Keep the Groq key in Render.
4. In **User Management**, assign HOD to each approved account and set its actual institutional department. Use the same department spelling on requester and reviewer accounts. Saved faculty assignments and workflow versions remain in place. Legacy group-level assignments to **Faculty / HOD** also accept an HOD from the requester’s department. Individually assigned legacy stages retain their named reviewer, so review pending items before changing that reviewer’s role. Use **Head of Department** for new department stages. The existing administrator uses the **Admin** role and their existing password. If there are zero administrator accounts, run `flask --app backend.app create-admin` from an authenticated Render shell and enter the password at the hidden prompt.
5. Before promoting the change to `main`, smoke-test `/api/health`, all four logins and dashboard URLs, a role mismatch, a cross-department HOD denial, and a workflow requiring a real Groq call. In AI Builder, an eligible webhook-related prompt deliberately takes the fallback path. Verify its result reports `source: groq` or a readable provider error. Coordinate the backend and frontend production releases because login requests now require `role`. Repeat the checks on production using authorized accounts and test data. Sessions created before this release need one new sign-in.
5. Open **AI & ML Intelligence** as administrator to see the recorded request and actual model metrics. Open **Assistant** and ask which applications are incomplete.

See [FlowPilot operating guide](USER_GUIDE.md) for the full role walkthrough and [model training](MODEL_TRAINING.md) for model regeneration.
