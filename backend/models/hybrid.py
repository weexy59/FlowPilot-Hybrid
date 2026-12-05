from ..extensions import db
from .base import Entity, ref


class MLProcessingLog(Entity, db.Model):
    actor_id = ref("user", nullable=True)
    request_type = db.Column(db.String(40), nullable=False, index=True)
    engine = db.Column(db.String(16), nullable=False, index=True)
    model_version = db.Column(db.String(120))
    duration_ms = db.Column(db.Integer, nullable=False)
    confidence = db.Column(db.Float)
    status = db.Column(db.String(20), nullable=False)
    category = db.Column(db.String(32))
    fallback = db.Column(db.Boolean, nullable=False, default=False)


class MLTrainingRun(Entity, db.Model):
    actor_id = ref("user", nullable=True)
    status = db.Column(db.String(20), nullable=False)
    metrics = db.Column(db.JSON, nullable=False, default=dict)
    completed_at = db.Column(db.DateTime)


class ReviewAnnotation(Entity, db.Model):
    application_id = ref("application")
    actor_id = ref("user")
    analysis_id = ref("application_analysis", nullable=True)
    flags_reviewed = db.Column(db.Boolean, nullable=False, default=False)
    priority_override = db.Column(db.String(12))
    notes = db.Column(db.String(1500), nullable=False, default="")


class EventInventory(Entity, db.Model):
    __table_args__ = (db.UniqueConstraint("workflow_id", "event_key"),)
    workflow_id = ref("workflow")
    event_key = db.Column(db.String(160), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    seats_taken = db.Column(db.Integer, nullable=False, default=0)


class EventRegistration(Entity, db.Model):
    __table_args__ = (db.UniqueConstraint("inventory_id", "student_id"),)
    inventory_id = ref("event_inventory")
    application_id = ref("application")
    student_id = ref("user")
    status = db.Column(db.String(16), nullable=False)
