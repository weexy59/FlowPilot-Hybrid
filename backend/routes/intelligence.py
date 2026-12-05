from collections import Counter, defaultdict

from flask import Blueprint, request

from ..extensions import db
from ..ml.train_model import ARTIFACTS
from ..models import Application, ApplicationAnalysis, Approval, MLModelVersion, stamp
from ..services.application_intelligence_service import analyze, latest, present
from .auth import REVIEW_ROLES, authenticated
from .operations import application_json, approval_query, get_application

api = Blueprint("intelligence", __name__, url_prefix="/api/intelligence")


@api.get("/application/<application_id>")
@authenticated()
def application_analysis(user, application_id):
    get_application(user, application_id)
    rows = db.session.scalars(db.select(ApplicationAnalysis).filter_by(application_id=application_id)
                              .order_by(ApplicationAnalysis.created_at.desc()))
    return {"items": [present(row, student=user.role == "STUDENT") for row in rows]}


@api.post("/analyze/<application_id>")
@api.post("/reanalyze/<application_id>")
@authenticated("ADMIN", *REVIEW_ROLES)
def rerun(user, application_id):
    application = get_application(user, application_id)
    result = analyze(application)
    db.session.commit()
    return {"analysis": present(result)}, 201


def queue_items(user):
    rows = db.session.scalars(approval_query(user).filter_by(decision="PENDING").order_by(Approval.created_at)).all()
    applications = {row.application_id: row.application for row in rows}
    return [application_json(row) for row in applications.values()]


@api.get("/priority-queue")
@authenticated("ADMIN", *REVIEW_ROLES)
def priority_queue(user):
    priority = request.args.get("priority")
    ranking = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, None: 4}
    items = [row for row in queue_items(user) if row["analysis"]]
    if priority in ranking and priority:
        items = [row for row in items if row["analysis"]["predicted_priority"] == priority]
    if request.args.get("review") == "true":
        items = [row for row in items if row["analysis"]["requires_review"]]
    return {"items": sorted(items, key=lambda row: (ranking[row["analysis"]["predicted_priority"]],
                                                     -row["analysis"]["priority_score"]))}


@api.get("/incomplete-applications")
@authenticated("ADMIN", *REVIEW_ROLES)
def incomplete(user):
    if user.role == "ADMIN":
        rows = db.session.scalars(db.select(Application).filter_by(status="NEEDS_CORRECTION"))
        items = [application_json(row) for row in rows]
    else:
        items = [row for row in queue_items(user) if row["analysis"] and row["analysis"]["completeness_status"] == "INCOMPLETE"]
    return {"items": items}


@api.get("/analytics")
@authenticated("ADMIN")
def analytics(_):
    from ..services.workflow_schema import form_of
    applications = db.session.scalars(db.select(Application)).all()
    analyzed = [(item, latest(item.id)) for item in applications]
    analyzed = [(item, result) for item, result in analyzed if result]
    priorities = Counter(result.predicted_priority or "UNAVAILABLE" for _, result in analyzed)
    completeness = Counter(result.completeness_status for _, result in analyzed)
    categories = Counter(form_of(item.execution.version.definition)["category"] for item, _ in analyzed)
    trends = defaultdict(Counter)
    for item, result in analyzed:
        trends[item.created_at.date().isoformat()][result.predicted_priority or "UNAVAILABLE"] += 1
    return dict(total=len(analyzed), priorities=dict(priorities), completeness=dict(completeness),
                categories=dict(categories), review=sum(result.requires_review for _, result in analyzed),
                anomalous=sum(bool(result.anomaly_flags) for _, result in analyzed),
                duplicates=sum(any("DUPLICATE" in flag["type"] for flag in result.anomaly_flags) for _, result in analyzed),
                trends=[dict(date=date, **counts) for date, counts in sorted(trends.items())])


def model_json(row):
    return dict(name=row.model_name, version=row.model_version, dataset=row.training_dataset_version,
                metrics=row.evaluation_metrics, created_at=stamp(row.created_at), active=row.is_active)


@api.get("/model-versions")
@authenticated("ADMIN")
def versions(_):
    return {"items": [model_json(row) for row in db.session.scalars(db.select(MLModelVersion).order_by(MLModelVersion.created_at.desc()))]}


@api.get("/model-metrics")
@authenticated("ADMIN")
def model_metrics(_):
    model = db.session.scalar(db.select(MLModelVersion).filter_by(is_active=True))
    return {"model": model_json(model) if model else None, "artifact_available": (ARTIFACTS / "priority_model.joblib").exists()}
