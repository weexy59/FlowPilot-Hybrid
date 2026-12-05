import json
import os
import time
from base64 import b64encode
from datetime import timedelta

import click
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

from .extensions import db
from .routes.auth import EMAIL
from .ml.train_model import ARTIFACTS, train
from .models import Application, Approval, MLModelVersion, User, Workflow, WorkflowTemplate, WorkflowVersion, now
from .services import workflow_engine as engine
from .services.templates import definitions

PASSWORD = "FlowPilot-demo-2026"
ACCOUNTS = [
    ("Avanthi Rao", "admin@flowpilot.test", "ADMIN", "Operations"),
    ("Priya Menon", "faculty@flowpilot.test", "FACULTY", "CSE"),
    ("Meera Iyer", "hod@flowpilot.test", "FACULTY", "HOD"),
    ("Rahul Sharma", "student@flowpilot.test", "STUDENT", "CSE"),
]


def seed_templates():
    for category, graph in definitions():
        if not db.session.scalar(db.select(WorkflowTemplate.id).filter_by(name=graph["name"])):
            db.session.add(WorkflowTemplate(name=graph["name"], description=graph["description"],
                                            category=category, definition=graph))
    db.session.commit()


def seed_demo():
    users = {}
    for name, email, role, department in ACCOUNTS:
        user = db.session.scalar(db.select(User).filter_by(email=email))
        if not user:
            user = User(name=name, email=email, password_hash=generate_password_hash(PASSWORD),
                        role=role, department=department)
            db.session.add(user)
        users[email] = user
    db.session.flush()
    admin = users["admin@flowpilot.test"]
    faculty = users["faculty@flowpilot.test"]
    student = users["student@flowpilot.test"]
    for index, (_, graph) in enumerate(definitions()):
        workflow = db.session.scalar(db.select(Workflow).filter_by(name=graph["name"], created_by=admin.id))
        if workflow:
            continue
        workflow = Workflow(name=graph["name"], description=graph["description"], created_by=admin.id,
                            revision=1, status="PUBLISHED" if index < 3 else "DRAFT")
        db.session.add(workflow)
        db.session.flush()
        version = WorkflowVersion(workflow_id=workflow.id, number=1, definition=graph)
        db.session.add(version)
        db.session.flush()
        if index < 3:
            workflow.published_version_id = version.id
        if index == 0:
            for offset, decision in [(4, "APPROVED"), (2, "REJECTED"), (0, None)]:
                begin = now().date() + timedelta(days=6 + offset)
                application = engine.start(workflow, version, student, {
                    "student_name": "Rahul Sharma", "usn": "1BM24CS001", "department": "CSE",
                    "reason": "Urgent medical appointment" if decision is None else "Personal commitment",
                    "start_date": begin.isoformat(), "end_date": (begin + timedelta(days=1)).isoformat(),
                    "supporting_document": {"name": "sample.pdf", "data": b64encode(b"%PDF-1.4\n%%EOF\n").decode()},
                }, {})
                if decision:
                    application.created_at -= timedelta(days=offset)
                    application.execution.created_at -= timedelta(days=offset)
                    row = db.session.scalar(db.select(Approval).filter_by(application_id=application.id))
                    row.created_at -= timedelta(days=offset)
                    engine.decide(row, faculty, decision, "Reviewed during the demo setup.")
    db.session.commit()


def register_commands(app):
    @app.cli.command("upgrade-hybrid")
    def upgrade_hybrid():
        db.create_all()
        click.echo("FlowPilot schema is ready. Existing tables and records are preserved.")

    @app.cli.command("train-local")
    def train_local():
        from .services.model_management import TrainingBusy, train_models
        db.create_all()
        try:
            run = train_models()
        except TrainingBusy as exc:
            raise click.ClickException(str(exc)) from exc
        if run.status != "completed":
            raise click.ClickException("Training failed. Check artifact and dataset directory permissions.")
        for name, report in run.metrics.items():
            click.echo(f"{name}: held-out macro F1 {report['test']['macro_f1']:.3f}")

    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        seed_templates()
        click.echo("Database and five workflow templates are ready.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        email, name = email.strip().lower(), name.strip()
        if not 1 <= len(name) <= 100 or len(email) > 254 or not EMAIL.fullmatch(email) or not 10 <= len(password) <= 128:
            raise click.ClickException("Enter a valid name, email and password of 10–128 characters.")
        if db.session.scalar(db.select(User.id).filter_by(email=email)):
            raise click.ClickException("An account already uses this email.")
        db.session.add(User(name=name, email=email, role="ADMIN", password_hash=generate_password_hash(password)))
        db.session.commit()
        click.echo("Administrator created.")

    @app.cli.command("seed-demo")
    def seed():
        if os.getenv("DEMO_SEED", "").lower() != "true":
            raise click.ClickException("Set DEMO_SEED=true for a local development database.")
        db.create_all()
        seed_templates()
        seed_demo()
        click.echo("Development-only accounts and requests are ready.")

    @app.cli.command("train-priority")
    @click.option("--reuse", is_flag=True, help="Register a previously trained model from the artifact directory.")
    def train_priority(reuse):
        db.create_all()
        if reuse:
            if not (ARTIFACTS / "priority_model.joblib").is_file():
                raise click.ClickException("The saved model artifact is missing.")
            metadata = json.loads((ARTIFACTS / "model_metadata.json").read_text())
        else:
            metadata = train()
        db.session.query(MLModelVersion).update({"is_active": False})
        row = db.session.scalar(db.select(MLModelVersion).filter_by(model_version=metadata["model_version"]))
        if not row:
            row = MLModelVersion(model_version=metadata["model_version"])
            db.session.add(row)
        row.model_name = metadata["model_name"]
        row.model_path = str(ARTIFACTS / "priority_model.joblib")
        row.training_dataset_version = metadata["dataset_version"]
        row.evaluation_metrics = metadata
        row.is_active = True
        db.session.commit()
        click.echo(f"{row.model_name}: synthetic held-out accuracy {metadata['test']['accuracy']:.1%}.")

    @app.cli.command("worker")
    @click.option("--once", is_flag=True)
    def worker(once):
        while True:
            try:
                engine.resume_delays()
            except SQLAlchemyError:
                if once:
                    raise
                app.logger.warning("Delay worker encountered a database error and will retry.")
            finally:
                db.session.remove()
            if once:
                return
            time.sleep(2)
