from collections import Counter, defaultdict
from statistics import mean
from time import perf_counter

from flask import Blueprint, abort, request

from ..extensions import db
from ..ml.local_models import NAMES, load
from ..ml.predict_priority import load_model
from ..ml.text_data import CATEGORIES
from ..ml.train_model import ARTIFACTS
from ..models import MLProcessingLog, MLTrainingRun, ReviewAnnotation, Workflow, stamp
from ..services import intelligence_router as router
from ..services.application_intelligence_service import analyze, latest, present
from ..services.model_management import TrainingBusy, train_models
from ..services.workflow_optimizer import optimize
from .auth import REVIEW_ROLES, authenticated, payload, string
from .operations import get_application
from .workflows import newest, page, save_new, workflow_for

api = Blueprint("ml", __name__, url_prefix="/api/ml")


def local_reports():
    reports = {}
    for name in NAMES:
        bundle = load(name)
        reports[name] = bundle["metadata"] if bundle else None
    try:
        artifact = ARTIFACTS / "priority_model.joblib"
        metadata = ARTIFACTS / "model_metadata.json"
        _, reports["priority"] = load_model(artifact.stat().st_mtime_ns, metadata.stat().st_mtime_ns)
    except (OSError, ValueError, ImportError, AttributeError, EOFError, TypeError):
        reports["priority"] = None
    return reports


def training_json(row, detail=False):
    return dict(id=row.id, status=row.status, created_at=stamp(row.created_at), completed_at=stamp(row.completed_at),
                models=row.metrics if detail else list(row.metrics))


@api.get("/health")
@authenticated("ADMIN")
def health(_):
    reports = local_reports()
    return {"mode": router.mode(), "groq_configured": router.groq_enabled(),
            "models": {key: {"available": bool(report), "version": (report or {}).get("version") or
                             (report or {}).get("model_version")} for key, report in reports.items()},
            "categories": [{"id": key, "name": label} for key, (label, _) in CATEGORIES.items()]}


@api.post("/classify-workflow")
@authenticated("ADMIN")
def classify(user):
    prompt = string(payload(), "prompt", 8000)
    started = perf_counter()
    result = router.classify(prompt)
    return router.complete(user, "classify_workflow", started, {"classification": result},
                           status="success" if result["category"] else "clarification", classification=result)


@api.post("/generate-workflow")
@authenticated("ADMIN")
def generate(user):
    data = payload()
    selected = data.get("category")
    if selected is not None and (not isinstance(selected, str) or selected not in CATEGORIES):
        abort(422, "Choose one supported workflow category.")
    result, status = router.generate(user, string(data, "prompt", 8000), selected)
    if status != 200:
        return result, status
    saved, status = save_new(user, result["definition"])
    return {**result, **saved}, status


def saved_analysis(user, kind, rebuild=False):
    data = payload()
    row = get_application(user, string(data, "application_id", 36))
    started = perf_counter()
    result = latest(row.id)
    if rebuild or not result:
        result = analyze(row)
    analysis = present(result)
    if not rebuild:
        fields = {
            "predict_priority": ("predicted_priority", "prediction_confidence", "rule_priority", "priority_score", "explanation", "recommended_action"),
            "detect_anomalies": ("anomaly_flags", "requires_review"),
            "check_completeness": ("completeness_score", "completeness_status", "missing_fields", "missing_documents", "invalid_fields"),
        }
        analysis = {key: analysis[key] for key in fields[kind]}
    return router.complete(user, kind, started, {"analysis": analysis},
                           classification={"model_version": result.model_version, "confidence": result.prediction_confidence})


@api.post("/analyze-application")
@authenticated("ADMIN", *REVIEW_ROLES)
def analyze_application(user):
    return saved_analysis(user, "review_analysis", rebuild=True)


@api.post("/predict-priority")
@authenticated("ADMIN", *REVIEW_ROLES)
def predict_priority(user):
    return saved_analysis(user, "predict_priority")


@api.post("/detect-anomalies")
@authenticated("ADMIN", *REVIEW_ROLES)
def detect_anomalies(user):
    return saved_analysis(user, "detect_anomalies")


@api.post("/check-completeness")
@authenticated("ADMIN", *REVIEW_ROLES)
def check_completeness(user):
    return saved_analysis(user, "check_completeness")


@api.post("/optimize-workflow")
@authenticated("ADMIN")
def optimize_workflow(user):
    data = payload()
    key = string(data, "workflow_id", 36, required=False)
    definition = data.get("definition")
    if key:
        _, version = workflow_for(user, key)
        if definition is None:
            definition = version.definition
    start = perf_counter()
    result = optimize(definition, key)
    return router.complete(user, "optimize_workflow", start, result)


@api.post("/assistant")
@authenticated()
def assistant(user):
    data = payload()
    application_id = string(data, "application_id", 36, required=False) or None
    return router.assist(user, string(data, "question", 2000), application_id)


@api.get("/model-metrics")
@authenticated("ADMIN")
def metrics(_):
    rows = db.session.scalars(db.select(MLTrainingRun).order_by(MLTrainingRun.created_at.desc()).limit(15))
    return {"models": local_reports(), "training_history": [training_json(row) for row in rows]}


@api.get("/statistics")
@authenticated("ADMIN")
def statistics(_):
    rows = db.session.scalars(db.select(MLProcessingLog)).all()
    engines = Counter(row.engine for row in rows)
    by_engine = defaultdict(list)
    generated = Counter()
    categories = Counter()
    for row in rows:
        by_engine[row.engine].append(row.duration_ms)
        if row.request_type == "generate_workflow" and row.status == "success":
            generated[row.engine] += 1
            categories[row.category or "unclassified"] += 1
    counts = Counter(row.status for row in rows)
    nonlocal_runs = sum(row.fallback for row in rows)
    optimization = Counter(row.status for row in rows if row.request_type == "optimize_workflow")
    return {"total": len(rows), "engines": dict(engines), "average_ms": {key: round(mean(items)) for key, items in by_engine.items()},
            "status_counts": dict(counts), "fallbacks": nonlocal_runs,
            "local_percentage": round(100 * engines["local"] / len(rows), 1) if rows else 0,
            "fallback_percentage": round(100 * nonlocal_runs / len(rows), 1) if rows else 0,
            "generated": dict(generated), "workflow_categories": dict(categories),
            "optimization_requests": sum(optimization.values())}


@api.get("/history")
@authenticated("ADMIN")
def history(_):
    query = db.select(MLProcessingLog)
    if request.args.get("engine") in ("local", "groq"):
        query = query.filter_by(engine=request.args["engine"])
    items, pagination = page(query.order_by(MLProcessingLog.created_at.desc()))
    return {"items": [dict(id=row.id, type=row.request_type, engine=row.engine, model_version=row.model_version,
                          duration_ms=row.duration_ms, confidence=row.confidence, timestamp=stamp(row.created_at),
                          status=row.status, category=row.category, fallback=row.fallback) for row in items], **pagination}


@api.post("/retrain")
@authenticated("ADMIN")
def retrain(user):
    try:
        run = train_models(user.id)
    except TrainingBusy as exc:
        abort(409, str(exc))
    if run.status != "completed":
        return {"training": training_json(run), "error": "Training failed. Check written artifact and dataset directory permissions."}, 500
    return {"training": training_json(run, True)}, 201


def annotation_json(row):
    return dict(id=row.id, analysis_id=row.analysis_id, flags_reviewed=row.flags_reviewed,
                priority_override=row.priority_override, notes=row.notes, created_at=stamp(row.created_at))


@api.get("/applications/<key>/review")
@authenticated("ADMIN", *REVIEW_ROLES)
def get_review(user, key):
    get_application(user, key)
    query = db.select(ReviewAnnotation).filter_by(application_id=key).order_by(ReviewAnnotation.created_at.desc())
    return {"items": [annotation_json(row) for row in db.session.scalars(query.limit(20))]}


@api.post("/applications/<key>/review")
@authenticated("ADMIN", *REVIEW_ROLES)
def save_review(user, key):
    get_application(user, key)
    data = payload()
    reviewed = data.get("flags_reviewed", False)
    override = data.get("priority_override") or None
    if type(reviewed) is not bool or override not in (None, "LOW", "MEDIUM", "HIGH", "CRITICAL"):
        abort(422, "Choose a valid review state and priority.")
    notes = string(data, "notes", 1500, required=False)
    if not (notes or reviewed or override):
        abort(422, "Add a note, mark the flags reviewed, or set a human priority.")
    analysis = latest(key)
    row = ReviewAnnotation(application_id=key, actor_id=user.id, analysis_id=analysis.id if analysis else None,
                           flags_reviewed=reviewed, priority_override=override, notes=notes)
    db.session.add(row)
    db.session.commit()
    return {"review": annotation_json(row)}, 201


@api.get("/workflow-issues")
@authenticated("ADMIN")
def workflow_issues(_):
    rows = db.session.scalars(db.select(Workflow).where(Workflow.status != "ARCHIVED")
                              .order_by(Workflow.updated_at.desc()).limit(10)).all()
    items = []
    for workflow in rows:
        version = newest(workflow)
        if not version:
            continue
        result = optimize(version.definition, workflow.id)
        if result["issues"]:
            items.append({"id": workflow.id, "name": workflow.name, "issues": result["issues"],
                          "proposal_available": bool(result["proposal"])})
    return {"items": items, "checked": len(rows)}
