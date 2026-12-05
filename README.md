# FlowPilot

FlowPilot turns natural-language process descriptions into workflows people can publish and run. A requester submits a form defined by the workflow, the Flask engine saves the application and executes its graph, and an authorized reviewer’s decision resumes the run. Each execution keeps its original workflow version and a node-level audit trail.

Follow the [FlowPilot operating guide](docs/USER_GUIDE.md) for step-by-step instructions for students, reviewers, administrators, and local operators.

## Hybrid intelligence

FlowPilot now generates supported workflows locally, with optional Groq fallback for complex requests. The hybrid release includes four trained models, their synthetic datasets, and an additive database upgrade. The AI Builder, workflow optimizer, scoped assistant, application review notes and AI & ML Intelligence Dashboard use the same database and execution engine.

- [Setup and startup](docs/SETUP_GUIDE.md)
- [Hybrid architecture](docs/ML_ARCHITECTURE.md)
- [Training and datasets](docs/MODEL_TRAINING.md)
- [API reference](docs/API_DOCUMENTATION.md)
- [Testing report](docs/TESTING_REPORT.md)

## Run locally

Run the commands below from the project root. This workspace was verified on macOS with Python **3.13.7**, Node **24.19.0**, and npm **11.17.0**. Use Node 24 and Python 3.13 for the same dependency set. On Windows, use the executable paths under `.venv\Scripts\`.

```bash
cd /Users/avnibhargava/Documents/ChatGPT/hackathon
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

For a fresh checkout, create local configuration. This command preserves an existing local environment file.

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from secrets import token_urlsafe

backend = Path(".env")
if not backend.exists():
    template = Path(".env.example").read_text()
    backend.write_text(template.replace("JWT_SECRET_KEY=\n", f"JWT_SECRET_KEY={token_urlsafe(48)}\n"))
    backend.chmod(0o600)
frontend = Path("frontend/.env.local")
if not frontend.exists():
    frontend.write_text(Path("frontend/.env.example").read_text())
PY
.venv/bin/flask --app backend.app init-db
.venv/bin/flask --app backend.app train-local
DEMO_SEED=true .venv/bin/flask --app backend.app seed-demo
```

Start the services in separate terminals from the project root.

```bash
.venv/bin/flask --app backend.app run --port 5001
```

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

Open [FlowPilot locally](http://127.0.0.1:5173/). The frontend forwards `/api` to port 5001 in development. Use the seeded workflows to run real approvals locally when a Groq key is unavailable. To run scheduled Delay nodes, start a third process from the project root.

```bash
.venv/bin/flask --app backend.app worker
```

### Demo accounts

All four local accounts use the development-only password **`FlowPilot-demo-2026`**.

| Role | Name | Email |
| --- | --- | --- |
| Administrator | Avanthi Rao | `admin@flowpilot.test` |
| Faculty reviewer | Priya Menon | `faculty@flowpilot.test` |
| HOD reviewer | Meera Iyer | `hod@flowpilot.test` |
| Student requester | Rahul Sharma | `student@flowpilot.test` |

The seed adds all five templates, published intake workflows, and demonstration approvals including an active leave request for Rahul. Use separate browser contexts when showing the requester and reviewer in parallel.

### Environment

| Variable | Scope | Purpose |
| --- | --- | --- |
| `JWT_SECRET_KEY` | Flask | At least 32 characters. Generate a separate secret for each deployment. |
| `DATABASE_URL` | Flask and worker | Defaults to local `instance/flowpilot.sqlite`. Also accepts a PostgreSQL connection URI. |
| `CORS_ORIGINS` | Flask | Comma-separated exact frontend origins. |
| `AI_MODE` | Flask | `local_only`, `groq_disabled`, `hybrid`, or `groq_fallback`. Defaults to `hybrid`. |
| `ML_CONFIDENCE_THRESHOLD` | Flask | Minimum probability for a model-only category. Defaults to `0.70`. |
| `GROQ_API_KEY` | Flask | Use a key from the [Groq Console](https://console.groq.com/keys). Configure it only on the backend. |
| `GROQ_MODEL` | Flask | Defaults to the configurable `openai/gpt-oss-120b` model. |
| `DEMO_SEED` | Flask CLI | Explicitly enable development-only account seeding. |
| `PRIORITY_THRESHOLDS` | Flask | Three ascending cutoffs for medium, high and critical. Defaults to `40,70,85`. |
| `ML_ARTIFACT_DIR` | Flask and training | Optional filesystem directory for the trusted local model and metadata. |
| `VITE_API_URL` | Vite build | Defaults to `/api` in development. Use the full deployed Flask API URL for Vercel. |

Flask calls the [Groq Chat Completions API](https://console.groq.com/docs/api-reference) through HTTPX. Workflow and drafting requests use text and JSON Object Mode with application-side validation. Vite requires only the Flask API URL. A missing key returns a clear unavailable response in AI tools. Workflows, templates, forms, execution, approval and in-app notifications continue locally.

## Architecture

```mermaid
flowchart LR
    React["React · Vite · React Flow"] -->|"Bearer JWT / JSON"| Flask["Flask Blueprints"]
    Flask --> Graph["Pydantic schema and graph checks"]
    Flask --> Groq["Groq structured generation"]
    Graph --> Engine["Workflow interpreter"]
    Engine <--> DB[("SQLite / PostgreSQL")]
    Engine --> ML["Form checks and scikit-learn priorities"]
    Worker["Delay worker"] --> Engine
    Reviewer["Assigned human reviewer"] -->|"Approve or reject"| React
    React --> Charts["Recharts monitoring and analytics"]
```

- **Workflow authoring.** Create manually, start from a template or ask Groq for a draft. Pydantic validates node configs and graph integrity. Publishing checks active assignees, and draft edits create new versions. The AI modification preview displays added, removed and changed nodes and connections before saving.
- **Execution.** Submission binds an application to the published version ID. The interpreter handles typed, allowlisted nodes and persists at approval, correction and delay steps. Condition variables resolve against JSON context. Approval claims use an atomic status update, and node savepoints allow safe retries with idempotent in-app notifications.
- **Application intelligence.** Reusable form rules check completeness and dates, flag potential duplicates and overlaps, and preserve analysis history. A scikit-learn pipeline predicts priority independently from the configurable rule-based score. The faculty queue shows the signals, an explanation and the availability of the model. A trained model never issues an approval decision.
- **Access.** The API checks each role and each resource. Select Admin, Student, Faculty, or HOD at sign-in. Public sign-up creates students. Faculty decisions are limited to the assigned individual or group, HOD decisions are scoped to the department, and students see their own submissions and actionable completeness details. Attachments are authenticated downloads with a 1 MB file limit and a PDF, PNG or JPEG signature check.

### Directory layout

```text
hackathon/
├── .env.example
├── README.md
├── backend/
│   ├── app.py                     Flask factory and configuration
│   ├── extensions.py              SQLAlchemy and JWT setup
│   ├── manage.py                  Init, seed, model and worker commands
│   ├── requirements.txt           Pinned Python dependencies
│   ├── start-production.sh       Gunicorn startup
│   ├── models/                   SQLAlchemy entities
│   ├── routes/                   Auth, workflows, operations and intelligence
│   ├── services/                 Groq, validation, forms, templates and engine
│   ├── ml/                       Data generation, training and inference
│   └── tests/                    API and persistence tests
├── frontend/
│   ├── package.json
│   ├── package-lock.json         Exact React, Vite and browser test dependencies
│   ├── vite.config.js
│   ├── vercel.json
│   ├── src/                      App shell, shared UI and role-specific pages
│   └── tests/                    Playwright workflows
└── docs/
    ├── USER_GUIDE.md             Role walkthroughs and troubleshooting
    ├── HACKATHON.md              Project brief, pitch, demonstration and judge Q&A
    └── FlowPilot.postman_collection.json
```

Database and ML artifacts are generated locally. `npm --prefix frontend ls --depth=0` lists the installed frontend versions, and `backend/requirements.txt` pins the direct Python dependencies. The stack uses React 19.3.1, Vite 8.4.1, Tailwind 4.3.5, React Flow 12.12.1, Axios 1.22.0, Recharts 3.11.3, Flask 3.1.3, Pydantic 2.14.4, HTTPX 0.29.0 and scikit-learn 1.9.1.

### Database relationships

| Entity | Key data and relationships |
| --- | --- |
| Users | Unique email, hashed password, role, department and active state |
| Workflows | Owner, status, optimistic revision, current published version |
| Workflow versions | Unique workflow/version number and definition snapshot |
| Executions | Workflow/version/requester, current node, JSON context, state and timestamps |
| Applications | Unique execution, requester, form data, records and status |
| Approvals | Unique execution/node, user or group assignment, decision actor, timestamp and remarks |
| Notifications | Recipient, related execution, idempotency key and read state |
| Execution logs | Node, timestamp, result and audit event |
| Templates and workflow events | Reusable definitions and workflow lifecycle activity |
| Analyses and feature snapshots | Versioned analyses, model output, validation flags and features |
| Model versions | Artifact identity, synthetic dataset metadata and evaluation metrics |

### API

Requests after sign-in send `Authorization: Bearer <access_token>`. JSON failures include `error`, graph validation failures use `errors`, and form validation can include `field_errors`. List endpoints accepting pagination use `page` and `per_page` and return the total and page count.

| Area | Endpoints under `/api` |
| --- | --- |
| Health and authentication | `GET /health`, `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Users | `GET/POST /users`, `PATCH /users/{id}` |
| Workflows | `GET/POST /workflows`, `GET/PUT /workflows/{id}`, `POST /workflows/{id}/{publish,duplicate,archive}`, `GET /workflows/{id}/versions`, `POST /workflows/{validate,simulate}` |
| Templates | `GET/POST /templates`, `POST /templates/{id}/use` |
| Groq | `POST /ai/{generate-workflow,modify-workflow,draft-notification,workflow-assistant}` |
| Forms and applications | `GET /forms/{workflow_id}`, `POST /forms/submit`, `GET /student/applications`, `GET /student/applications/{id}`, `POST /student/applications/{id}/resubmit`, `GET /applications/{id}/files/{field}` |
| Approvals | `GET /approvals`, `GET /approvals/pending`, `GET /approvals/{id}`, `POST /approvals/{id}/{approve,reject}` |
| Executions | `GET /executions`, `GET /executions/{id}`, `GET /executions/{id}/{logs,progress}`, `POST /executions/{id}/{retry,cancel,explain-error}` |
| Notifications | `GET /notifications`, `PATCH /notifications/{id}/read` |
| Analytics | `GET /analytics/{overview,workflows,executions,activity}` |
| Intelligence | `GET /intelligence/application/{id}`, `POST /intelligence/{analyze,reanalyze}/{id}`, `GET /intelligence/{priority-queue,incomplete-applications,analytics,model-metrics,model-versions}` |

Import the [Postman collection](docs/FlowPilot.postman_collection.json) to sign in, inspect the demo queue and run a complete approval request through the API.

## Implementation milestones

1. Local environment, dependency resolution and development configuration.
2. Database initialization, template and demo seeding, JWT authentication and role checks.
3. Shared React workspace, routing, design tokens and role dashboards.
4. Groq request service, structured output validation and draft workflow generation.
5. React Flow authoring, configurable node settings, publishing and version comparison.
6. JSON-driven forms, uploads, submissions and correction handling.
7. Persistent workflow execution, branching, delay worker and safe retries.
8. Faculty decisions, resumption, status changes and notification delivery.
9. Execution monitoring, templates, analytics, application intelligence, AI modification and simulation.
10. Backend and browser verification, production build, deployment configuration and the demo guide.


## Testing

Run from the project root.

```bash
.venv/bin/python -m pytest backend/tests -q
npm --prefix frontend run build
cd frontend
npx playwright install chromium
npm run test
```

Run Playwright against a seeded **development** database with Flask and Vite running. It creates and publishes a test workflow and submits and decides applications. Set `FLOWPILOT_CHROME` to use an existing Chrome executable, or `FLOWPILOT_BASE_URL` to target another local Vite server. The backend tests use independent temporary SQLite databases. The Groq contract tests use controlled responses and also test the missing-key response. Live verification requires a valid Groq key.

### Application intelligence evaluation

The synthetic generator creates 1,800 records using a fixed seed. Labels combine urgency, proximity, category, duration, completeness, attachments, consistency indicators and random variation. The training pipeline fits preprocessing on the stratified training split, compares four candidates on validation macro F1 and urgent-class recall, and reports per-class precision, recall and F1 on a separate test split. The included hybrid priority model reached **70.7% synthetic held-out accuracy**. The training report records results for all four models. The model report and confusion matrix appear in the app after training.

Forecasts use workflow category, urgency count from explicitly configured fields, requested dates and duration, attachment count, completeness, anomaly count and submission hour. Names, identifiers, sensitive demographics and raw free text are excluded from the model feature snapshot. Explanations compare the estimated probability with a reference value for one feature at a time. Synthetic labels reflect chosen demo rules and cannot establish real-world effectiveness or fairness. Missing models produce an explicit unavailable result alongside rule-based review information.

## Deployment

Use the existing Render and Vercel services. Follow the [production rollout checklist](docs/SETUP_GUIDE.md#production-rollout) for the database preflight and coordinated deployment.

1. **Render API**. Connect the repository as a Python Web Service with the repository root as its root directory. Select Python 3.13. Use build command `pip install -r backend/requirements.txt && python -m backend.ml.train_model && python -m backend.ml.train_hybrid` and start command `sh backend/start-production.sh`. Use `/api/health` for the health check and set the Flask environment variables securely. If the database has no administrator, provision the first one with `flask --app backend.app create-admin` from an authenticated Render shell after initialization. [Render Flask deployment](https://render.com/docs/deploy-flask)
2. **Database and worker**. Use a Render PostgreSQL database with the same internal `DATABASE_URL` on the API and optional background worker. The worker start command is `flask --app backend.app worker`. For a single-host SQLite deployment, put the database at an absolute URI such as `sqlite:////var/data/flowpilot.sqlite` and run the API and delay worker on the same host with the same mounted persistent volume. Render disks attach to individual services, so a separate Render worker needs a shared database. [Render PostgreSQL](https://render.com/docs/postgresql-creating-connecting), [persistent disks](https://render.com/docs/disks), [background workers](https://render.com/docs/background-workers)
3. **Vercel frontend**. Set the root directory to `frontend` and use the Vite framework preset. Set `VITE_API_URL` to your full HTTPS Flask origin plus `/api`. Add the exact HTTPS frontend origin to Flask’s `CORS_ORIGINS`. The included SPA rewrite serves React Router routes on direct navigation. [Vercel Vite SPA guidance](https://vercel.com/i/react-typescript-vite)

### Scope and next steps

The hackathon build uses one intake form per graph, acyclic workflow definitions, a scheduled delay worker, in-app notifications, and SQLAlchemy schema initialization for fresh environments. Simulation previews the path until it reaches an unresolved human decision, correction or delay. Attachments use bounded SQLite/SQLAlchemy JSON storage. A production rollout should add an explicit migration workflow, login rate limits, institutional identity, attachment scanning and object storage, operational monitoring, retention controls, and institutional validation for the model. External email is optional and currently absent; notification nodes use the built-in inbox.

See the [hackathon guide](docs/HACKATHON.md) for the abstract, methodology, two-minute pitch, five-minute demonstration, and judge Q&A.
