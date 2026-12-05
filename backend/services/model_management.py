import os

from flask import current_app

from ..extensions import db
from ..ml.train_hybrid import train_all
from ..ml.train_model import ARTIFACTS, train
from ..models import MLModelVersion, MLTrainingRun, now


class TrainingBusy(Exception):
    pass


def register_priority(metadata):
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


def train_models(actor_id=None):
    # An advisory lock file shared by WSGI processes using the same artifact directory.
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    lock = ARTIFACTS / ".training.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise TrainingBusy("Another local model training run holds the artifact lock.") from exc
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(str(os.getpid()))
        run = MLTrainingRun(actor_id=actor_id, status="running")
        db.session.add(run)
        db.session.commit()
        try:
            models = train_all()
            priority = train()
            register_priority(priority)
            run.metrics = {**models, "priority": priority}
            run.status = "completed"
        except Exception as exc:
            current_app.logger.error("Local model training failed (%s)", type(exc).__name__)
            db.session.rollback()
            run.status = "failed"
        run.completed_at = now()
        db.session.commit()
        return run
    finally:
        lock.unlink(missing_ok=True)
