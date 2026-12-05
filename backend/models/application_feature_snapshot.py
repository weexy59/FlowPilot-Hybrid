from ..extensions import db
from .base import Entity, ref


class ApplicationFeatureSnapshot(Entity, db.Model):
    application_id = ref("application")
    analysis_id = ref("application_analysis")
    features = db.Column(db.JSON, nullable=False)
