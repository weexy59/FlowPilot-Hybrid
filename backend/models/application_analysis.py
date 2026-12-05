from ..extensions import db
from .base import Entity, ref


class ApplicationAnalysis(Entity, db.Model):
    application_id = ref("application")
    model_version = db.Column(db.String(80))
    predicted_priority = db.Column(db.String(12))
    prediction_confidence = db.Column(db.Float)
    priority_score = db.Column(db.Integer, nullable=False)
    completeness_status = db.Column(db.String(20), nullable=False)
    completeness_score = db.Column(db.Integer, nullable=False)
    missing_fields = db.Column(db.JSON, nullable=False)
    invalid_fields = db.Column(db.JSON, nullable=False)
    anomaly_flags = db.Column(db.JSON, nullable=False)
    explanation = db.Column(db.JSON, nullable=False)
    recommended_action = db.Column(db.String(250), nullable=False)
    rule_priority = db.Column(db.String(12), nullable=False)
    requires_review = db.Column(db.Boolean, nullable=False)
