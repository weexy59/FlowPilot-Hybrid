import operator
import re
from datetime import timedelta

from flask import current_app
from sqlalchemy import update

from ..extensions import db
from ..ml.feature_engineering import dates
from ..models import Application, Approval, ExecutionLog, Notification, User, WorkflowExecution, now
from . import application_intelligence_service as intelligence
from .event_registration import allocate, event_key, inventory
from .workflow_policies import policy_context, policy_for
from .forms import public_answers, validate_answers
from .workflow_schema import form_of

TEMPLATE = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_.]*)\s*\}\}")
WAITING = ("WAITING_FOR_APPROVAL", "WAITING_FOR_INPUT", "WAITING_FOR_DELAY")
LEGACY_HOD_GROUP = "HOD"


class FlowError(Exception):
    pass


def lookup(context, path):
    value = context
    for key in path.split("."):
        value = value.get(key) if isinstance(value, dict) else None
    return value


def render(value, context):
    if not isinstance(value, str):
        return value
    match = TEMPLATE.fullmatch(value)
    if match:
        resolved = lookup(context, match[1])
        return resolved if not isinstance(resolved, (list, dict)) else None
    def replacement(item):
        resolved = lookup(context, item[1])
        return "" if resolved is None or isinstance(resolved, (dict, list)) else str(resolved)
    return TEMPLATE.sub(replacement, value)


def condition(config, context):
    left = lookup(context, config["variable"])
    right = config["value"]
    op = config["operator"]
    empty = left is None or left == "" or left == []
    if op in ("is_empty", "is_not_empty"):
        return empty if op == "is_empty" else not empty
    if op == "contains":
        return isinstance(left, (str, list)) and right is not None and (
            str(right).casefold() in left.casefold() if isinstance(left, str) else right in left
        )
    if op == "equals":
        return left == right
    if op == "not_equals":
        return left != right
    if left is None or right is None or isinstance(left, bool) or isinstance(right, bool):
        return False
    comparator = {"greater_than": operator.gt, "less_than": operator.lt,
                  "greater_or_equal": operator.ge, "less_or_equal": operator.le}[op]
    try:
        return comparator(left, right)
    except TypeError:
        return False


def log(execution, action, details=None, result="OK"):
    db.session.add(ExecutionLog(execution_id=execution.id, node_id=execution.current_node_id,
                                action=action, details=details or {}, result=result))


def notify(execution, user_id, key, title, message):
    unique = f"{execution.id}:{key}:{user_id}"
    existing = db.session.scalar(db.select(Notification.id).filter_by(key=unique))
    if not existing:
        db.session.add(Notification(execution_id=execution.id, user_id=user_id, key=unique,
                                    title=title, message=str(message or "")[:2000]))
        log(execution, "NOTIFICATION_CREATED", {"title": title})


def advance(execution, branch="next"):
    edge = next((item for item in execution.version.definition["edges"]
                 if item["source"] == execution.current_node_id and item["branch"] == branch), None)
    if edge is None:
        raise FlowError("This node has no connection for the selected branch.")
    execution.current_node_id = edge["target"]


def execute_start_node(execution, application, node):
    return "next"


def apply_intelligence(execution, application, result):
    analysis = intelligence.present(result)
    form = form_of(execution.version.definition)
    start, end = dates(form, application.data)
    policy = policy_for(form, application.data)
    remaining = None
    if policy.get("category") == "event" and policy.get("capacity"):
        existing = inventory(execution.workflow_id, event_key(application.data))
        remaining = max(0, min(existing.capacity, policy["capacity"]) - existing.seats_taken) if existing else policy["capacity"]
    execution.context = {
        **execution.context, "data": public_answers(application.data), "status": application.status,
        "duration_days": (end - start).days + 1 if start and end else None,
        "analysis": analysis, "policy": policy_context(form, application.data, application.created_at, remaining),
    }


def execute_form_node(execution, application, node):
    config = node["config"]
    result = intelligence.analyze(application)
    apply_intelligence(execution, application, result)
    if result.missing_fields or result.invalid_fields:
        application.status = "NEEDS_CORRECTION"
        execution.status = "WAITING_FOR_INPUT"
        notify(execution, application.student_id, f"correction:{result.id}",
               "Application needs an update", "Open your application to review and correct the highlighted fields.")
        log(execution, "CORRECTION_REQUESTED", {"missing": result.missing_fields, "invalid": list(result.invalid_fields)})
        return None
    return "next"


def execute_analysis_node(execution, application, node):
    result = intelligence.latest(application.id)
    if result is None:
        result = intelligence.analyze(application)
    apply_intelligence(execution, application, result)
    log(execution, "APPLICATION_ANALYZED", {"analysis_id": result.id})
    return "next"


def approvers(config, requester_department=None):
    query = db.select(User).filter_by(role=config["assigned_role"], active=True)
    if config["assigned_role"] == "HOD":
        query = query.where(User.department != "")
    if config.get("assigned_user"):
        query = query.filter_by(id=config["assigned_user"])
    if config.get("department"):
        query = query.filter_by(department=config["department"])
    recipients = list(db.session.scalars(query))
    if (config["assigned_role"] == "FACULTY" and config.get("department") == LEGACY_HOD_GROUP
            and not config.get("assigned_user") and requester_department != ""):
        recipients.extend(approvers({"assigned_role": "HOD", "department": requester_department}))
    return recipients


def execute_approval_node(execution, application, node):
    config = node["config"]
    if config["assigned_role"] == "HOD":
        department = application.student.department
        if not department or (config["department"] and config["department"] != department):
            raise FlowError("HOD review requires a requester in the assigned department.")
        config = {**config, "department": department}
    recipients = approvers(config, application.student.department)
    if not recipients:
        raise FlowError("No active approver matches this assignment.")
    approval = Approval(execution_id=execution.id, application_id=application.id, node_id=node["id"],
                        assigned_to=config["assigned_user"], assigned_role=config["assigned_role"],
                        assigned_department=config["department"])
    db.session.add(approval)
    execution.status = "WAITING_FOR_APPROVAL"
    for recipient in recipients:
        notify(execution, recipient.id, f"assignment:{node['id']}", "Approval requested", execution.version.definition["name"])
    log(execution, "APPROVAL_REQUESTED", {"role": config["assigned_role"]})
    return None


def execute_condition_node(execution, application, node):
    branch = "true" if condition(node["config"], execution.context) else "false"
    log(execution, "CONDITION_EVALUATED", {"branch": branch, "variable": node["config"]["variable"]})
    return branch


def execute_action_node(execution, application, node):
    config = node["config"]
    if config["action"] == "set_status":
        application.status = config["value"]
        execution.context = {**execution.context, "status": application.status}
    elif config["action"] == "event_registration":
        application.status = allocate(application, execution)
        execution.context = {**execution.context, "status": application.status}
    else:
        application.records = {**application.records, config["key"]: render(config["value"], execution.context)}
        execution.context = {**execution.context, "records": application.records}
    log(execution, "DATABASE_ACTION", {"action": config["action"], "field": config["key"]})
    return "next"


def execute_notification_node(execution, application, node):
    config = node["config"]
    recipient = config["recipient"]
    recipients = [application.student_id] if recipient == "requester" else db.session.scalars(
        db.select(User.id).filter_by(role=recipient.upper(), active=True)
    ).all()
    for user_id in recipients:
        notify(execution, user_id, node["id"], config["title"], render(config["message"], execution.context))
    return "next"


def execute_delay_node(execution, application, node):
    execution.resume_at = now() + timedelta(seconds=node["config"]["seconds"])
    execution.status = "WAITING_FOR_DELAY"
    log(execution, "DELAY_SCHEDULED", {"seconds": node["config"]["seconds"]})
    return None


def execute_end_node(execution, application, node):
    config = node["config"]
    if config["status"] != "COMPLETED":
        application.status = config["status"]
    elif application.status == "PENDING":
        application.status = execution.context.get("decision") or "COMPLETED"
    execution.context = {**execution.context, "status": application.status}
    execution.status = "COMPLETED"
    execution.completed_at = now()
    notify(execution, application.student_id, "completed", "Workflow completed", render(config["message"], execution.context))
    log(execution, "EXECUTION_COMPLETED", {"status": application.status})
    return None


HANDLERS = {
    "START": execute_start_node, "FORM": execute_form_node, "APPLICATION_ANALYSIS": execute_analysis_node,
    "APPROVAL": execute_approval_node, "CONDITION": execute_condition_node, "ACTION": execute_action_node,
    "NOTIFICATION": execute_notification_node, "DELAY": execute_delay_node, "END": execute_end_node,
}


def run(execution, application):
    nodes = {node["id"]: node for node in execution.version.definition["nodes"]}
    while execution.status == "RUNNING":
        try:
            with db.session.begin_nested():
                node = nodes[execution.current_node_id]
                log(execution, "NODE_ENTERED", {"label": node["label"]})
                branch = HANDLERS[node["type"]](execution, application, node)
                if branch is not None or execution.status == "COMPLETED":
                    log(execution, "NODE_COMPLETED", {"label": node["label"]})
                if branch is not None:
                    advance(execution, branch)
        except Exception as exc:
            if not isinstance(exc, FlowError):
                current_app.logger.error("Workflow step failed (%s)", type(exc).__name__)
            execution.status = "FAILED"
            execution.error = str(exc) if isinstance(exc, FlowError) else "The workflow step could not finish. Retry after checking its configuration."
            execution.completed_at = now()
            log(execution, "NODE_FAILED", {"message": execution.error, "label": nodes[execution.current_node_id]["label"]}, "ERROR")


def start(workflow, version, user, values, errors):
    node = next(node for node in version.definition["nodes"] if node["type"] == "START")
    execution = WorkflowExecution(workflow_id=workflow.id, workflow_version_id=version.id,
                                  requester_id=user.id, current_node_id=node["id"],
                                  context={"form_errors": errors})
    application = Application(execution=execution, student_id=user.id, data=values, status="PENDING")
    db.session.add_all([execution, application])
    db.session.flush()
    log(execution, "EXECUTION_STARTED")
    run(execution, application)
    return application


def claim(execution, expected):
    result = db.session.execute(update(WorkflowExecution).where(
        WorkflowExecution.id == execution.id, WorkflowExecution.status == expected,
        WorkflowExecution.current_node_id == execution.current_node_id
    ).values(status="RUNNING"))
    return result.rowcount == 1


def decide(approval, actor, decision, remarks):
    execution = approval.application.execution
    if approval.decision != "PENDING" or execution.current_node_id != approval.node_id or not claim(execution, "WAITING_FOR_APPROVAL"):
        raise FlowError("This approval is no longer pending.")
    approval.decision, approval.decided_by, approval.decided_at, approval.remarks = decision, actor.id, now(), remarks
    application = approval.application
    execution.context = {**execution.context, "decision": decision, "remarks": remarks,
                         "decisions": {**execution.context.get("decisions", {}), approval.node_id: decision}}
    log(execution, "APPROVAL_DECIDED", {"decision": decision, "actor": actor.id})
    notify(execution, application.student_id, f"decision:{approval.node_id}", "Approval stage updated",
           f"{execution.version.definition['name']}: {decision.lower()}.")
    log(execution, "NODE_COMPLETED")
    advance(execution, decision.lower())
    run(execution, application)


def application_for(execution):
    return db.session.scalar(db.select(Application).filter_by(execution_id=execution.id))


def resume_delays():
    due = db.session.scalars(db.select(WorkflowExecution).where(
        WorkflowExecution.status == "WAITING_FOR_DELAY", WorkflowExecution.resume_at <= now()
    ).order_by(WorkflowExecution.resume_at).limit(100)).all()
    for execution in due:
        if claim(execution, "WAITING_FOR_DELAY"):
            execution.resume_at = None
            log(execution, "NODE_COMPLETED")
            advance(execution)
            run(execution, application_for(execution))
        db.session.commit()
    return len(due)


def simulate(graph, answers, decisions, files=None):
    form = form_of(graph)
    values, missing, invalid = validate_answers(form, answers, files)
    nodes = {node["id"]: node for node in graph["nodes"]}
    key = next(node["id"] for node in nodes.values() if node["type"] == "START")
    start_date, end_date = dates(form, values)
    context = {"data": public_answers(values), "status": "PENDING", "records": {}, "policy": policy_context(form, values, now(), policy_for(form, values).get("capacity")),
               "duration_days": (end_date - start_date).days + 1 if start_date and end_date else None}
    trace = []
    while True:
        node = nodes[key]
        kind, config, branch = node["type"], node["config"], "next"
        trace.append({"id": key, "label": node["label"], "type": kind})
        if kind == "FORM" and (missing or invalid):
            return dict(status="WAITING_FOR_INPUT", trace=trace, missing=missing, errors=invalid)
        if kind == "APPROVAL":
            decision = decisions.get(key)
            if decision not in config["decisions"]:
                return dict(status="WAITING_FOR_APPROVAL", trace=trace, decisions=config["decisions"])
            context["decision"], branch = decision, decision.lower()
        if kind == "CONDITION":
            branch = "true" if condition(config, context) else "false"
        if kind == "ACTION":
            if config["action"] == "set_status":
                context["status"] = config["value"]
            elif config["action"] == "event_registration":
                context["status"] = "CONFIRMED" if context["policy"]["remaining_capacity"] else "WAITLISTED"
            else:
                context["records"][config["key"]] = render(config["value"], context)
        if kind == "APPLICATION_ANALYSIS":
            from ..ml.feature_engineering import extract
            from ..ml.predict_priority import predict
            from ..ml.priority_scorer import label, score
            features = extract(form, values, now(), 100, [])
            priority, confidence, _, _ = predict(features)
            context["analysis"] = dict(predicted_priority=priority, prediction_confidence=confidence,
                                       completeness_status="COMPLETE", completeness_score=100,
                                       priority_score=score(features), rule_priority=label(score(features)))
        if kind == "DELAY":
            return dict(status="WAITING_FOR_DELAY", trace=trace, seconds=config["seconds"])
        if kind == "END":
            final = context["status"] if config["status"] == "COMPLETED" and context["status"] != "PENDING" else config["status"]
            return dict(status="COMPLETED", trace=trace, application_status=final, records=context["records"])
        trace[-1]["branch"] = branch
        key = next(edge["target"] for edge in graph["edges"] if edge["source"] == key and edge["branch"] == branch)
