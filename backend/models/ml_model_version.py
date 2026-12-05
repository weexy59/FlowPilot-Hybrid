from ..extensions import db
from .base import Entity


class MLModelVersion(Entity, db.Model):
    model_name = db.Column(db.String(100), nullable=False)
    model_version = db.Column(db.String(80), nullable=False, unique=True)
    model_path = db.Column(db.String(400), nullable=False)
    training_dataset_version = db.Column(db.String(80), nullable=False)
    evaluation_metrics = db.Column(db.JSON, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False)
