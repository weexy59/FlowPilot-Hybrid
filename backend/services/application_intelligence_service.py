from ..extensions import db
from ..ml.anomaly_detector import detect, policy_flags, statistical_flag
from ..ml.completeness_checker import completeness
from ..ml.feature_engineering import extract
from ..ml.predict_priority import predict
from ..ml.priority_scorer import label, score
from ..models import Application, ApplicationAnalysis, ApplicationFeatureSnapshot, MLProcessingLog, WorkflowExecution, stamp
from time import perf_counter
from .event_registration import event_key, inventory
from .workflow_policies import policy_context, policy_for
from .forms import validate_answers
from .workflow_schema import form_of


def latest(application_id):
    return db.session.scalar(db.select(ApplicationAnalysis).filter_by(application_id=application_id)
                             .order_by(ApplicationAnalysis.created_at.desc(), ApplicationAnalysis.id.desc()).limit(1))


def analyze(application, form=None, missing=None, invalid=None):
    started = perf_counter()
    form = form if form is not None else form_of(application.execution.version.definition)
    if missing is None or invalid is None:
        files = {key: value for key, value in application.data.items() if isinstance(value, dict)}
        _, missing, invalid = validate_answers(form, application.data, files)
        invalid = {**application.execution.context.get("form_errors", {}), **invalid}
    status, percentage = completeness(form, missing, invalid)
    previous = db.session.scalars(
        db.select(Application.data).join(WorkflowExecution, WorkflowExecution.id == Application.execution_id)
        .where(Application.student_id == application.student_id, Application.id != application.id,
               WorkflowExecution.workflow_id == application.execution.workflow_id,
               Application.status.in_(["PENDING", "APPROVED", "CONFIRMED", "WAITLISTED", "NEEDS_CORRECTION"])).order_by(Application.created_at.desc()).limit(100)
    ).all()
    flags = detect(form, application.data, previous, invalid)
    policy = policy_for(form, application.data)
    other_identities = []
    remaining = None
    if policy.get("category") == "event" and policy.get("capacity"):
        current = inventory(application.execution.workflow_id, event_key(application.data))
        remaining = max(0, min(current.capacity, policy["capacity"]) - current.seats_taken) if current else policy["capacity"]
        if application.data.get("usn") and application.data.get("event"):
            other_identities = db.session.scalars(db.select(Application.data)
                .join(WorkflowExecution, WorkflowExecution.id == Application.execution_id)
                .where(WorkflowExecution.workflow_id == application.execution.workflow_id,
                       Application.student_id != application.student_id,
                       db.func.lower(db.func.trim(Application.data["usn"].as_string())) == str(application.data["usn"]).strip().lower())
                .limit(20)).all()
    context = policy_context(form, application.data, application.created_at, remaining)
    flags.extend(policy_flags(form, application.data, previous, other_identities, missing, context))
    features = extract(form, application.data, application.created_at, percentage, flags, context)
    anomaly = statistical_flag({**features, "duration": features["duration"] or 0,
                                "invalid": len(invalid), "missing": len(missing)})
    if anomaly:
        flags.append(anomaly)
        features["flags"] = len(flags)
    prediction, confidence, metadata, reasons = predict(features)
    points = score(features)
    rule_class = label(points)
    requires_review = bool(flags or missing or not prediction or prediction != rule_class or confidence < .55)
    if missing:
        recommendation = "Provide the missing required information."
    elif flags:
        recommendation = "Check the flagged details before deciding."
    elif not prediction:
        recommendation = "ML prediction is unavailable. Review using the form details and rule-based score."
    elif requires_review:
        recommendation = "Verify the suggested priority during human review."
    elif prediction in ("HIGH", "CRITICAL"):
        recommendation = "Review promptly."
    else:
        recommendation = "Review in the regular queue."
    result = ApplicationAnalysis(
        application_id=application.id, model_version=metadata["model_version"] if metadata else None,
        predicted_priority=prediction, prediction_confidence=confidence, priority_score=points,
        rule_priority=rule_class, completeness_status=status, completeness_score=percentage,
        missing_fields=missing, invalid_fields=invalid, anomaly_flags=flags, explanation=reasons,
        recommended_action=recommendation, requires_review=requires_review,
    )
    db.session.add(result)
    db.session.flush()
    db.session.add(ApplicationFeatureSnapshot(application_id=application.id, analysis_id=result.id, features=features))
    db.session.add(MLProcessingLog(request_type="analyze_application", engine="local",
                                   model_version=result.model_version, confidence=confidence,
                                   duration_ms=round((perf_counter() - started) * 1000), status="success",
                                   category=policy.get("category")))
    return result


def present(result, student=False):
    if result is None:
        return None
    data = dict(created_at=stamp(result.created_at), completeness_status=result.completeness_status,
                completeness_score=result.completeness_score, missing_fields=result.missing_fields,
                invalid_fields=result.invalid_fields)
    data["missing_documents"] = [flag["field"] for flag in result.anomaly_flags if flag["type"] == "MISSING_DOCUMENT"]
    if not student:
        data.update(
            model_version=result.model_version, predicted_priority=result.predicted_priority,
            prediction_confidence=result.prediction_confidence, priority_score=result.priority_score,
            rule_priority=result.rule_priority, anomaly_flags=result.anomaly_flags, explanation=result.explanation,
            recommended_action=result.recommended_action, requires_review=result.requires_review,
        )
    return data
