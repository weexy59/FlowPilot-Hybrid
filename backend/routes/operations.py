from collections import Counter, defaultdict
from datetime import date, timedelta
from io import BytesIO
from statistics import mean

from flask import Blueprint, abort, request, send_file
from sqlalchemy import and_, case, or_, update

from ..extensions import db
from ..models import Application, ApplicationAnalysis, Approval, ExecutionLog, Notification, ReviewAnnotation, User, Workflow, WorkflowEvent, WorkflowExecution, WorkflowVersion, now, stamp
from ..services import application_intelligence_service as intelligence
from ..services import workflow_engine as engine
from ..services.forms import public_answers, validate_answers
from ..services.workflow_schema import form_of
from .auth import REVIEW_ROLES, authenticated, payload, string
from .workflows import page

api = Blueprint("operations", __name__, url_prefix="/api")


def assignment(user):
    department = Approval.assigned_department == user.department
    assigned_role = Approval.assigned_role == user.role
    if user.role == "HOD":
        if not user.department:
            return Approval.id.is_(None)
        legacy = and_(
            Approval.assigned_role == "FACULTY",
            Approval.assigned_department == engine.LEGACY_HOD_GROUP,
            Approval.assigned_to.is_(None),
            Approval.application.has(Application.student.has(User.department == user.department)),
        )
        eligible = or_(and_(assigned_role, department), legacy)
        decided = and_(Approval.decided_by == user.id, eligible)
    else:
        decided = Approval.decided_by == user.id
        eligible = and_(assigned_role, or_(department, Approval.assigned_department.is_(None)))
    return or_(
        decided,
        and_(Approval.decision == "PENDING", eligible,
             or_(Approval.assigned_to == user.id, Approval.assigned_to.is_(None))),
    )


def scope(user, execution):
    if user.role == "ADMIN" or execution.requester_id == user.id:
        return True
    return user.role in REVIEW_ROLES and db.session.scalar(db.select(Approval.id).where(
        Approval.execution_id == execution.id, assignment(user)).limit(1)) is not None


def get_execution(user, key):
    execution = db.get_or_404(WorkflowExecution, key)
    if not scope(user, execution):
        abort(404, "Execution is unavailable.")
    return execution


def get_application(user, key):
    application = db.get_or_404(Application, key)
    if not scope(user, application.execution):
        abort(404, "Application is unavailable.")
    return application


def definition_for(workflow_id):
    workflow = db.get_or_404(Workflow, workflow_id)
    if workflow.status != "PUBLISHED":
        abort(404, "This workflow is unavailable for submissions.")
    return workflow, db.session.get(WorkflowVersion, workflow.published_version_id)


def execution_json(execution, detail=False):
    graph = execution.version.definition
    node = next(item for item in graph["nodes"] if item["id"] == execution.current_node_id)
    data = dict(id=execution.id, workflow_id=execution.workflow_id, workflow=graph["name"], version=execution.version.number,
                current_node_id=node["id"], current_node=node["label"], status=execution.status,
                started_at=stamp(execution.created_at), completed_at=stamp(execution.completed_at),
                resume_at=stamp(execution.resume_at), error=execution.error, requester=execution.requester.name)
    if detail:
        data["nodes"] = [{"id": item["id"], "label": item["label"], "type": item["type"]} for item in graph["nodes"]]
    return data


def approval_config(row):
    return next(node["config"] for node in row.application.execution.version.definition["nodes"] if node["id"] == row.node_id)


def override_query(application_id):
    return (db.select(ReviewAnnotation.priority_override)
            .where(ReviewAnnotation.application_id == application_id, ReviewAnnotation.priority_override.is_not(None))
            .order_by(ReviewAnnotation.created_at.desc(), ReviewAnnotation.id.desc()).limit(1))


def approval_json(row, detail=False):
    human_priority = db.session.scalar(override_query(row.application_id))
    data = dict(human_priority=human_priority, id=row.id, application_id=row.application_id, workflow=row.application.execution.version.definition["name"],
                student=row.application.student.name, department=row.application.student.department,
                execution_id=row.execution_id, stage=row.application.execution.current_node_id,
                assigned_to=row.assignee.name if row.assignee else row.assigned_role + (f" · {row.assigned_department}" if row.assigned_department else ""),
                decision=row.decision, remarks=row.remarks, created_at=stamp(row.created_at), decided_at=stamp(row.decided_at),
                analysis=intelligence.present(intelligence.latest(row.application_id)))
    if detail:
        data["application"] = application_json(row.application, detail=True)
        cfg = approval_config(row)
        data["instructions"], data["decisions"], data["require_rejection_reason"] = cfg["instructions"], cfg["decisions"], cfg["require_rejection_reason"]
    return data


def application_json(application, detail=False, student=False):
    execution = application.execution
    analysis = intelligence.present(intelligence.latest(application.id), student=student)
    data = dict(id=application.id, execution_id=execution.id, workflow=execution.version.definition["name"],
                workflow_id=execution.workflow_id, status=application.status, execution_status=execution.status,
                submitted_at=stamp(application.created_at), requester=application.student.name, analysis=analysis)
    if detail:
        rows = db.session.scalars(db.select(Approval).filter_by(application_id=application.id).order_by(Approval.created_at))
        data.update(
            answers=public_answers(application.data), records=application.records,
            form=form_of(execution.version.definition),
            history=[dict(decision=row.decision, remarks=row.remarks, decided_at=stamp(row.decided_at),
                          stage=next(node["label"] for node in execution.version.definition["nodes"] if node["id"] == row.node_id))
                     for row in rows],
        )
    return data


def input_data(data, form, existing_files=None):
    answers, files = data.get("answers", {}), data.get("files", {})
    if not isinstance(answers, dict) or not isinstance(files, dict):
        abort(422, "Answers and files must be JSON objects.")
    values, missing, errors = validate_answers(form, answers, {**(existing_files or {}), **files})
    names = {field["name"] for field in form["fields"]}
    unknown = errors.keys() - names
    if unknown or ((missing or errors) and not form["allow_corrections"]):
        return None, {"field_errors": {**{key: "This field is required." for key in missing}, **errors},
                      "error": "Review the highlighted fields."}
    return (values, errors), None


@api.get("/forms/<key>")
@authenticated()
def get_form(_, key):
    _, version = definition_for(key)
    return {"form": form_of(version.definition), "version_id": version.id, "workflow": version.definition["name"]}


@api.post("/forms/submit")
@authenticated("STUDENT")
def submit(user):
    data = payload()
    workflow, version = definition_for(string(data, "workflow_id", 36))
    if data.get("version_id") != version.id:
        abort(409, "This form has changed. Reopen the current version before submitting.")
    result, error = input_data(data, form_of(version.definition))
    if error:
        return error, 422
    application = engine.start(workflow, version, user, *result)
    db.session.commit()
    return {"application": application_json(application, detail=True, student=True)}, 201


@api.post("/student/applications/<key>/resubmit")
@authenticated("STUDENT")
def resubmit(user, key):
    application = get_application(user, key)
    execution = application.execution
    existing = {key: value for key, value in application.data.items() if isinstance(value, dict)}
    result, error = input_data(payload(), form_of(execution.version.definition), existing)
    if error:
        return error, 422
    if not engine.claim(execution, "WAITING_FOR_INPUT"):
        abort(409, "This application is no longer waiting for corrections.")
    values, errors = result
    application.data, application.status = values, "PENDING"
    execution.context = {**execution.context, "form_errors": errors}
    engine.log(execution, "APPLICATION_RESUBMITTED")
    engine.run(execution, application)
    db.session.commit()
    return {"application": application_json(application, detail=True, student=True)}


@api.get("/student/applications")
@authenticated("STUDENT")
def applications(user):
    query = db.select(Application).filter_by(student_id=user.id)
    counts = dict(db.session.execute(db.select(Application.status, db.func.count(Application.id))
                  .where(Application.student_id == user.id).group_by(Application.status)).all())
    if request.args.get("history") == "true":
        query = query.join(WorkflowExecution).where(WorkflowExecution.status.in_(("COMPLETED", "FAILED", "CANCELLED")))
    rows, pagination = page(query.order_by(Application.created_at.desc()))
    return {"items": [application_json(row, student=True) for row in rows], "counts": counts, **pagination}


@api.get("/student/applications/<key>")
@authenticated()
def application_detail(user, key):
    return {"application": application_json(get_application(user, key), detail=True, student=user.role == "STUDENT")}


@api.get("/applications/<key>/files/<field>")
@authenticated()
def attachment(user, key, field):
    from base64 import b64decode
    item = get_application(user, key).data.get(field)
    if not isinstance(item, dict):
        abort(404, "Attachment is unavailable.")
    response = send_file(BytesIO(b64decode(item["data"])), download_name=item["name"],
                         as_attachment=True, mimetype="application/octet-stream", max_age=0)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


def approval_query(user):
    query = db.select(Approval)
    return query.where(assignment(user)) if user.role in REVIEW_ROLES else query


@api.get("/approvals")
@api.get("/approvals/")
@api.get("/approvals/pending")
@authenticated("ADMIN", *REVIEW_ROLES)
def approvals(user):
    query = approval_query(user)
    status = "PENDING" if request.path.endswith("/pending") else request.args.get("decision")
    if status in ("PENDING", "APPROVED", "REJECTED", "CANCELLED"):
        query = query.filter_by(decision=status)
    if status == "REVIEWED":
        query = query.where(Approval.decided_at.is_not(None))
    if status == "PENDING" or request.args.get("priority"):
        analysis_id = (db.select(ApplicationAnalysis.id)
                       .where(ApplicationAnalysis.application_id == Approval.application_id)
                       .order_by(ApplicationAnalysis.created_at.desc(), ApplicationAnalysis.id.desc())
                       .limit(1).correlate(Approval).scalar_subquery())
        query = query.outerjoin(ApplicationAnalysis, ApplicationAnalysis.id == analysis_id)
        priority = request.args.get("priority")
        human_priority = override_query(Approval.application_id).correlate(Approval).scalar_subquery()
        effective_priority = db.func.coalesce(human_priority, ApplicationAnalysis.predicted_priority)
        ranks = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        if priority in ranks:
            query = query.where(effective_priority == priority)
        elif priority == "REVIEW":
            query = query.where(ApplicationAnalysis.requires_review.is_(True))
        elif priority == "INCOMPLETE":
            query = query.where(ApplicationAnalysis.completeness_status == "INCOMPLETE")
        query = query.order_by(case(ranks, value=effective_priority, else_=4))
    rows, pagination = page(query.order_by(Approval.created_at.desc()))
    return {"items": [approval_json(row) for row in rows], **pagination}


def get_approval(user, key):
    row = db.session.scalar(approval_query(user).filter_by(id=key))
    if row is None:
        abort(404, "Approval is unavailable.")
    return row


def can_decide(user, row):
    if user.role == "HOD" and row.assigned_role == "FACULTY":
        return (row.assigned_department == engine.LEGACY_HOD_GROUP and not row.assigned_to
                and bool(user.department) and row.application.student.department == user.department)
    return (row.assigned_role == user.role
            and (not row.assigned_to or row.assigned_to == user.id)
            and (not row.assigned_department or row.assigned_department == user.department))


@api.get("/approvals/<key>")
@authenticated("ADMIN", *REVIEW_ROLES)
def approval_detail(user, key):
    row = get_approval(user, key)
    return {"approval": {**approval_json(row, True), "can_decide": can_decide(user, row) and row.decision == "PENDING"}}


@api.post("/approvals/<key>/<verb>")
@authenticated("ADMIN", *REVIEW_ROLES)
def decide(user, key, verb):
    if verb not in ("approve", "reject"):
        abort(404)
    row = get_approval(user, key)
    if row.decision != "PENDING":
        abort(409, "This approval is no longer pending.")
    if not can_decide(user, row):
        abort(403, "This approval is assigned to another reviewer.")
    decision = {"approve": "APPROVED", "reject": "REJECTED"}[verb]
    config = approval_config(row)
    remarks = string(payload(), "remarks", 2000, required=decision == "REJECTED" and config["require_rejection_reason"])
    if decision not in config["decisions"]:
        abort(422, "This step does not support that decision.")
    try:
        engine.decide(row, user, decision, remarks)
    except engine.FlowError as exc:
        db.session.rollback()
        abort(409, str(exc))
    db.session.commit()
    return {"approval": approval_json(row, True)}


@api.get("/executions")
@authenticated()
def executions(user):
    query = db.select(WorkflowExecution)
    if user.role == "STUDENT":
        query = query.filter_by(requester_id=user.id)
    if user.role in REVIEW_ROLES:
        query = query.where(WorkflowExecution.id.in_(db.select(Approval.execution_id).where(assignment(user))))
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    rows, pagination = page(query.order_by(WorkflowExecution.created_at.desc()))
    return {"items": [execution_json(row) for row in rows], **pagination}


@api.get("/executions/<key>")
@authenticated()
def execution_detail(user, key):
    return {"execution": execution_json(get_execution(user, key), True)}


@api.get("/executions/<key>/logs")
@authenticated()
def execution_logs(user, key):
    get_execution(user, key)
    rows, pagination = page(db.select(ExecutionLog).filter_by(execution_id=key).order_by(ExecutionLog.created_at, ExecutionLog.id))
    return {"items": [dict(id=row.id, node_id=row.node_id, action=row.action, result=row.result,
                           details=row.details, timestamp=stamp(row.created_at)) for row in rows], **pagination}


@api.post("/executions/<key>/retry")
@authenticated("ADMIN")
def retry(user, key):
    execution = get_execution(user, key)
    if not engine.claim(execution, "FAILED"):
        abort(409, "Only failed executions can be retried.")
    execution.error = execution.completed_at = None
    engine.log(execution, "EXECUTION_RETRIED")
    engine.run(execution, engine.application_for(execution))
    db.session.commit()
    return {"execution": execution_json(execution, True)}


@api.post("/executions/<key>/cancel")
@authenticated("ADMIN")
def cancel(user, key):
    execution = get_execution(user, key)
    if execution.status not in (*engine.WAITING, "FAILED") or not engine.claim(execution, execution.status):
        abort(409, "This execution can no longer be cancelled.")
    execution.status, execution.completed_at, execution.resume_at = "CANCELLED", now(), None
    application = engine.application_for(execution)
    application.status = "CANCELLED"
    db.session.execute(update(Approval).where(Approval.execution_id == key, Approval.decision == "PENDING").values(decision="CANCELLED"))
    engine.log(execution, "EXECUTION_CANCELLED")
    engine.notify(execution, application.student_id, "cancelled", "Application cancelled", execution.version.definition["name"])
    db.session.commit()
    return {"execution": execution_json(execution, True)}


@api.get("/notifications")
@authenticated()
def notifications(user):
    query = db.select(Notification).filter_by(user_id=user.id)
    rows, pagination = page(query.order_by(Notification.created_at.desc()))
    unread = db.session.scalar(db.select(db.func.count()).select_from(Notification).filter_by(user_id=user.id, is_read=False))
    items = []
    for row in rows:
        execution = db.session.get(WorkflowExecution, row.execution_id) if row.execution_id else None
        items.append(dict(id=row.id, title=row.title, message=row.message, is_read=row.is_read,
                          created_at=stamp(row.created_at), execution_id=execution.id if execution and scope(user, execution) else None))
    return {"items": items, "unread": unread, **pagination}


@api.patch("/notifications/<key>/read")
@authenticated()
def read_notification(user, key):
    row = db.get_or_404(Notification, key)
    if row.user_id != user.id:
        abort(404, "Notification is unavailable.")
    row.is_read = True
    db.session.commit()
    return {"id": key, "is_read": True}


def metrics():
    executions = db.session.scalars(db.select(WorkflowExecution)).all()
    approvals = db.session.scalars(db.select(Approval)).all()
    workflows = db.session.scalars(db.select(Workflow)).all()
    statuses = Counter(row.status for row in executions)
    states = Counter(row.status for row in workflows)
    decisions = Counter(row.decision for row in approvals)
    execution_times = [(row.completed_at - row.created_at).total_seconds() for row in executions if row.status == "COMPLETED"]
    approval_times = [(row.decided_at - row.created_at).total_seconds() for row in approvals if row.decided_at]
    return {
        "workflows": len(workflows), "workflow_statuses": dict(states), "executions": len(executions),
        "execution_statuses": dict(statuses), "decisions": dict(decisions), "pending_approvals": decisions["PENDING"],
        "average_duration_seconds": round(mean(execution_times)) if execution_times else None,
        "average_approval_seconds": round(mean(approval_times)) if approval_times else None,
        "sample": len(executions) < 20,
    }, executions, approvals


@api.get("/analytics/overview")
@authenticated("ADMIN")
def overview(_):
    summary, _, _ = metrics()
    return summary


@api.get("/analytics/workflows")
@authenticated("ADMIN")
def workflow_metrics(_):
    rows = db.session.execute(db.select(
        Workflow.id, Workflow.name, WorkflowExecution.status, db.func.count(WorkflowExecution.id)
    ).join(WorkflowExecution, WorkflowExecution.workflow_id == Workflow.id, isouter=True)
      .group_by(Workflow.id, Workflow.name, WorkflowExecution.status)).all()
    items = {}
    for key, name, status, count in rows:
        item = items.setdefault(key, dict(id=key, name=name, count=0, failed=0))
        item["count"] += count
        item["failed"] += count if status == "FAILED" else 0
    return {"items": sorted(items.values(), key=lambda item: (-item["count"], item["name"]))}


@api.get("/analytics/executions")
@authenticated("ADMIN")
def execution_metrics(_):
    _, executions, approvals = metrics()
    trends, stages = defaultdict(Counter), defaultdict(list)
    for row in executions:
        trends[row.created_at.date().isoformat()][row.status] += 1
    for row in approvals:
        if row.decided_at:
            label = next(node["label"] for node in row.application.execution.version.definition["nodes"] if node["id"] == row.node_id)
            stages[label].append((row.decided_at - row.created_at).total_seconds())
    if trends:
        today = now().date()
        first = max(date.fromisoformat(min(trends)), today - timedelta(days=29))
        for offset in range((today - first).days + 1):
            trends.setdefault((first + timedelta(days=offset)).isoformat(), Counter())
        trends = {key: value for key, value in trends.items() if key >= first.isoformat()}
    return {"items": [dict(date=key, executions=sum(value.values()), **value) for key, value in sorted(trends.items())],
            "stages": sorted([dict(name=key, average_seconds=round(mean(times))) for key, times in stages.items()],
                             key=lambda item: -item["average_seconds"])}


@api.get("/executions/<key>/progress")
@authenticated()
def progress(user, key):
    get_execution(user, key)
    ids = db.session.scalars(db.select(ExecutionLog.node_id).filter_by(execution_id=key, action="NODE_COMPLETED").distinct())
    return {"completed": list(ids)}


@api.get("/analytics/activity")
@authenticated("ADMIN")
def activity(_):
    workflow_events = db.session.scalars(db.select(WorkflowEvent).order_by(WorkflowEvent.created_at.desc()).limit(6)).all()
    execution_events = db.session.execute(
        db.select(ExecutionLog, WorkflowExecution).join(WorkflowExecution, WorkflowExecution.id == ExecutionLog.execution_id)
        .where(ExecutionLog.action.in_(("EXECUTION_STARTED", "APPROVAL_DECIDED", "NODE_FAILED", "EXECUTION_COMPLETED")))
        .order_by(ExecutionLog.created_at.desc()).limit(6)
    ).all()
    items = [(row.created_at, dict(id=row.id, action=row.action, label=row.label, workflow_id=row.workflow_id))
             for row in workflow_events]
    items += [(row.created_at, dict(id=row.id, action=row.action, label=execution.version.definition["name"], execution_id=execution.id))
              for row, execution in execution_events]
    items.sort(key=lambda item: item[0], reverse=True)
    return {"items": [dict(item, timestamp=stamp(timestamp)) for timestamp, item in items[:6]]}


@api.post("/executions/<key>/explain-error")
@authenticated("ADMIN")
def explain_error(user, key):
    from ..services.intelligence_router import explain_failure
    execution = get_execution(user, key)
    if execution.status != "FAILED":
        abort(409, "This execution has no failed step to explain.")
    row = execution_json(execution)
    return explain_failure(user, row["current_node"], row["error"])
