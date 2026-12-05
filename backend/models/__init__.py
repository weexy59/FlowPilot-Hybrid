from ..extensions import db
from .base import Entity, identifier, now, ref, stamp
from .application_analysis import ApplicationAnalysis
from .ml_model_version import MLModelVersion
from .application_feature_snapshot import ApplicationFeatureSnapshot


class User(Entity, db.Model):
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(12), nullable=False)
    department = db.Column(db.String(80), nullable=False, default="")
    active = db.Column(db.Boolean, default=True, nullable=False)

    def public(self):
        return dict(id=self.id, name=self.name, email=self.email, role=self.role,
                    department=self.department, active=self.active)


class Workflow(Entity, db.Model):
    created_by = ref("user")
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    status = db.Column(db.String(16), index=True, nullable=False, default="DRAFT")
    published_version_id = ref("workflow_version", nullable=True, index=False)
    revision = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now, nullable=False)
    creator = db.relationship(User)


class WorkflowVersion(Entity, db.Model):
    __table_args__ = (db.UniqueConstraint("workflow_id", "number"),)
    workflow_id = ref("workflow")
    number = db.Column(db.Integer, nullable=False)
    definition = db.Column(db.JSON, nullable=False)


class WorkflowTemplate(Entity, db.Model):
    name = db.Column(db.String(140), nullable=False, unique=True)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(80), nullable=False)
    definition = db.Column(db.JSON, nullable=False)


class WorkflowExecution(Entity, db.Model):
    workflow_id = ref("workflow")
    workflow_version_id = ref("workflow_version")
    requester_id = ref("user")
    current_node_id = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(32), nullable=False, index=True, default="RUNNING")
    context = db.Column(db.JSON, nullable=False, default=dict)
    completed_at = db.Column(db.DateTime)
    resume_at = db.Column(db.DateTime, index=True)
    error = db.Column(db.String(500))
    version = db.relationship(WorkflowVersion)
    workflow = db.relationship(Workflow, foreign_keys=[workflow_id])
    requester = db.relationship(User)


class Application(Entity, db.Model):
    execution_id = db.Column(db.String(36), db.ForeignKey("workflow_execution.id"), unique=True, nullable=False)
    student_id = ref("user")
    data = db.Column(db.JSON, nullable=False)
    records = db.Column(db.JSON, nullable=False, default=dict)
    status = db.Column(db.String(24), nullable=False, default="PENDING")
    execution = db.relationship(WorkflowExecution)
    student = db.relationship(User)


class Approval(Entity, db.Model):
    __table_args__ = (db.UniqueConstraint("execution_id", "node_id"),)
    application_id = ref("application")
    execution_id = ref("workflow_execution")
    node_id = db.Column(db.String(80), nullable=False)
    assigned_to = ref("user", nullable=True)
    assigned_role = db.Column(db.String(12), nullable=False)
    assigned_department = db.Column(db.String(80))
    decision = db.Column(db.String(16), nullable=False, index=True, default="PENDING")
    decided_by = ref("user", nullable=True)
    decided_at = db.Column(db.DateTime)
    remarks = db.Column(db.Text, nullable=False, default="")
    application = db.relationship(Application)
    assignee = db.relationship(User, foreign_keys=[assigned_to])


class Notification(Entity, db.Model):
    user_id = ref("user")
    execution_id = ref("workflow_execution", nullable=True)
    key = db.Column(db.String(240), nullable=False, unique=True)
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)


class ExecutionLog(Entity, db.Model):
    execution_id = ref("workflow_execution")
    node_id = db.Column(db.String(80))
    action = db.Column(db.String(40), nullable=False)
    result = db.Column(db.String(24), nullable=False, default="OK")
    details = db.Column(db.JSON, nullable=False, default=dict)


class WorkflowEvent(Entity, db.Model):
    workflow_id = ref("workflow")
    actor_id = ref("user")
    action = db.Column(db.String(40), nullable=False)
    label = db.Column(db.String(140), nullable=False)

# Keep additive tables registered for db.create_all and the upgrade CLI.
from .hybrid import EventInventory, EventRegistration, MLProcessingLog, MLTrainingRun, ReviewAnnotation
