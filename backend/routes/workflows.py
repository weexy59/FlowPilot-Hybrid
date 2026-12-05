from flask import Blueprint, abort, request
from sqlalchemy import or_, update

from ..extensions import db
from ..models import Workflow, WorkflowEvent, WorkflowTemplate, WorkflowVersion, now, stamp
from ..services import intelligence_router, workflow_engine
from ..services.workflow_schema import suggestions, validate
from .auth import authenticated, payload, string

api = Blueprint("workflows", __name__, url_prefix="/api")


def page(query):
    number = max(1, request.args.get("page", 1, type=int))
    size = max(1, min(100, request.args.get("per_page", 25, type=int)))
    result = db.paginate(query, page=number, per_page=size, error_out=False)
    return result.items, {"page": number, "per_page": size, "total": result.total, "pages": result.pages}


def newest(workflow):
    return db.session.scalar(db.select(WorkflowVersion).filter_by(
        workflow_id=workflow.id).order_by(WorkflowVersion.number.desc()).limit(1))


def present(workflow, version=None, detail=False):
    graph = version.definition if version else None
    data = dict(id=workflow.id, name=graph["name"] if graph else workflow.name,
                description=graph["description"] if graph else workflow.description, status=workflow.status,
                creator=workflow.creator.name, updated_at=stamp(workflow.updated_at),
                published_version_id=workflow.published_version_id, revision=workflow.revision)
    if version:
        data.update(version=version.number, version_id=version.id)
    if detail:
        data["definition"] = graph
    return data


def save_new(user, graph):
    workflow = Workflow(name=graph["name"], description=graph["description"], created_by=user.id, revision=1)
    db.session.add(workflow)
    db.session.flush()
    version = WorkflowVersion(workflow_id=workflow.id, number=1, definition=graph)
    db.session.add(version)
    db.session.add(WorkflowEvent(workflow_id=workflow.id, actor_id=user.id, action="WORKFLOW_CREATED", label=workflow.name))
    db.session.commit()
    return {"workflow": present(workflow, version, True)}, 201


def workflow_for(user, key):
    workflow = db.get_or_404(Workflow, key)
    if user.role != "ADMIN" and workflow.status != "PUBLISHED":
        abort(404, "Workflow is unavailable.")
    version = newest(workflow) if user.role == "ADMIN" else db.session.get(WorkflowVersion, workflow.published_version_id)
    return workflow, version


def transition(workflow, data, **values):
    if type(data.get("revision")) is not int:
        abort(422, "Supply the current workflow revision.")
    result = db.session.execute(update(Workflow).where(
        Workflow.id == workflow.id, Workflow.revision == data["revision"]
    ).values(revision=data["revision"] + 1, updated_at=now(), **values))
    if not result.rowcount:
        abort(409, "The workflow changed. Reload it before saving.")


@api.route("/workflows", methods=["GET"])
@authenticated()
def list_workflows(user):
    query = db.select(Workflow)
    if user.role != "ADMIN":
        query = query.filter_by(status="PUBLISHED")
    elif request.args.get("status") in ("DRAFT", "PUBLISHED", "ARCHIVED"):
        query = query.filter_by(status=request.args["status"])
    if user.role == "ADMIN" and request.args.get("mine") == "true":
        query = query.filter_by(created_by=user.id)
    term = request.args.get("q", "").strip()[:120]
    if term:
        if user.role == "ADMIN":
            query = query.where(or_(Workflow.name.icontains(term, autoescape=True),
                                    Workflow.description.icontains(term, autoescape=True)))
        else:
            query = query.join(WorkflowVersion, WorkflowVersion.id == Workflow.published_version_id).where(or_(
                WorkflowVersion.definition["name"].as_string().icontains(term, autoescape=True),
                WorkflowVersion.definition["description"].as_string().icontains(term, autoescape=True),
            ))
    rows, pagination = page(query.order_by(Workflow.updated_at.desc()))
    return {"items": [present(row, newest(row) if user.role == "ADMIN" else
                              db.session.get(WorkflowVersion, row.published_version_id)) for row in rows],
            **pagination}


@api.post("/workflows")
@authenticated("ADMIN")
def create_workflow(user):
    graph, errors = validate(payload().get("definition"), publish=False)
    return ({"errors": errors}, 422) if errors else save_new(user, graph)


@api.get("/workflows/<key>")
@authenticated()
def workflow_detail(user, key):
    workflow, version = workflow_for(user, key)
    if user.role != "ADMIN":
        return {"workflow": present(workflow, version)}
    return {"workflow": present(workflow, version, True)}


@api.put("/workflows/<key>")
@authenticated("ADMIN")
def edit_workflow(user, key):
    workflow, version = workflow_for(user, key)
    if workflow.status == "ARCHIVED":
        abort(409, "Duplicate an archived workflow to edit it.")
    data = payload()
    graph, errors = validate(data.get("definition"), publish=False)
    if errors:
        return {"errors": errors}, 422
    transition(workflow, data, name=graph["name"], description=graph["description"])
    draft = WorkflowVersion(workflow_id=key, number=version.number + 1, definition=graph)
    db.session.add(draft)
    db.session.commit()
    return {"workflow": present(workflow, draft, True)}


@api.post("/workflows/<key>/publish")
@authenticated("ADMIN")
def publish_workflow(user, key):
    workflow, version = workflow_for(user, key)
    if workflow.status == "ARCHIVED":
        abort(409, "Duplicate an archived workflow before publishing.")
    data = payload()
    graph, errors = validate(version.definition)
    if errors:
        return {"errors": errors}, 422
    for node in graph["nodes"]:
        if node["type"] == "APPROVAL" and not workflow_engine.approvers(node["config"]):
            errors.append(f"{node['label']} has no matching active approver.")
    if errors:
        return {"errors": errors}, 422
    # Published snapshots are immutable, including their normalized schema defaults.
    transition(workflow, data, status="PUBLISHED")
    if graph != version.definition:
        version = WorkflowVersion(workflow_id=key, number=version.number + 1, definition=graph)
        db.session.add(version)
    db.session.flush()
    workflow.published_version_id = version.id
    db.session.add(WorkflowEvent(workflow_id=key, actor_id=user.id, action="WORKFLOW_PUBLISHED", label=graph["name"]))
    db.session.commit()
    return {"workflow": present(workflow, version, True)}


@api.post("/workflows/<key>/archive")
@authenticated("ADMIN")
def archive(user, key):
    workflow, version = workflow_for(user, key)
    transition(workflow, payload(), status="ARCHIVED")
    db.session.add(WorkflowEvent(workflow_id=key, actor_id=user.id, action="WORKFLOW_ARCHIVED", label=workflow.name))
    db.session.commit()
    return {"workflow": present(workflow, version)}


@api.post("/workflows/<key>/duplicate")
@authenticated("ADMIN")
def duplicate(user, key):
    _, version = workflow_for(user, key)
    name = version.definition["name"][:133] + " (copy)"
    return save_new(user, {**version.definition, "name": name})


@api.get("/workflows/<key>/versions")
@authenticated("ADMIN")
def versions(user, key):
    workflow_for(user, key)
    rows, pagination = page(db.select(WorkflowVersion).filter_by(workflow_id=key).order_by(WorkflowVersion.number.desc()))
    return {"items": [dict(id=row.id, number=row.number, definition=row.definition, created_at=stamp(row.created_at))
                      for row in rows], **pagination}


@api.post("/workflows/validate")
@authenticated("ADMIN")
def validate_workflow(_):
    graph, errors = validate(payload().get("definition"))
    return {"valid": not errors, "errors": errors, "suggestions": suggestions(graph) if graph and not errors else []}


@api.post("/workflows/simulate")
@authenticated("ADMIN")
def simulate(_):
    data = payload()
    graph, errors = validate(data.get("definition"))
    if errors:
        return {"errors": errors}, 422
    answers, decisions, files = (data.get(key, {}) for key in ("answers", "decisions", "files"))
    if not all(isinstance(item, dict) for item in (answers, decisions, files)):
        abort(422, "Answers, decisions and files must be JSON objects.")
    return workflow_engine.simulate(graph, answers, decisions, files)


@api.get("/templates")
@authenticated("ADMIN")
def templates(_):
    return {"items": [dict(id=row.id, name=row.name, description=row.description, category=row.category)
                      for row in db.session.scalars(db.select(WorkflowTemplate).order_by(WorkflowTemplate.name))]}


@api.post("/templates")
@authenticated("ADMIN")
def add_template(user):
    data = payload()
    _, version = workflow_for(user, string(data, "workflow_id", 36))
    graph, errors = validate(version.definition)
    if errors:
        return {"errors": errors}, 422
    name = string(data, "name", 140)
    if db.session.scalar(db.select(WorkflowTemplate.id).filter_by(name=name)):
        abort(409, "A template already uses that name.")
    row = WorkflowTemplate(name=name, description=graph["description"], definition=graph,
                           category=string(data, "category", 80))
    db.session.add(row)
    db.session.commit()
    return {"id": row.id}, 201


@api.post("/templates/<key>/use")
@authenticated("ADMIN")
def use_template(user, key):
    row = db.get_or_404(WorkflowTemplate, key)
    return save_new(user, row.definition)


def graph_diff(first, second):
    changes = {}
    for collection in ("nodes", "edges"):
        before = {item["id"]: item for item in first[collection]}
        after = {item["id"]: item for item in second[collection]}
        changes[collection] = {
            "added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
            "modified": sorted(key for key in before.keys() & after.keys() if before[key] != after[key]),
        }
    return changes


@api.post("/ai/generate-workflow")
@authenticated("ADMIN")
def generate(user):
    result, status = intelligence_router.generate(user, string(payload(), "prompt", 8000))
    if status != 200:
        return result, status
    saved, status = save_new(user, result["definition"])
    return {**result, **saved}, status


@api.post("/ai/modify-workflow")
@authenticated("ADMIN")
def modify(user):
    data = payload()
    _, version = workflow_for(user, string(data, "workflow_id", 36))
    base, errors = validate(data.get("definition", version.definition), publish=False)
    if errors:
        return {"errors": errors}, 422
    result, status = intelligence_router.modify(user, string(data, "prompt", 8000), base)
    if status == 200:
        result["changes"] = graph_diff(base, result["definition"])
    return result, status


@api.post("/ai/draft-notification")
@authenticated("ADMIN")
def draft_notification(user):
    return intelligence_router.draft_notification(user, string(payload(), "prompt", 4000))


@api.post("/ai/workflow-assistant")
@authenticated("ADMIN")
def discuss_workflow(user):
    data = payload()
    workflow, issues = validate(data.get("definition"), publish=False)
    if issues:
        return {"errors": issues}, 422
    history = data.get("history", [])
    if not isinstance(history, list) or len(history) > 4 or any(not isinstance(item, dict) for item in history):
        abort(422, "Provide up to four previous questions and answers.")
    turns = [dict(question=string(item, "question", 2000), answer=string(item, "answer", 2400)) for item in history]
    return intelligence_router.assist(user, string(data, "question", 2000), workflow=workflow, history=turns)
