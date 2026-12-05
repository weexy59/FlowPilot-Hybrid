from copy import deepcopy
from time import perf_counter
import re

from flask import current_app
from werkzeug.exceptions import HTTPException

from ..extensions import db
from ..models import MLProcessingLog
from ..ml.text_data import CATEGORIES
from . import ai_service
from .grounded_assistant import answer
from .local_workflows import NUMBER, UNSUPPORTED, compose, extracted_number, infer
from .workflow_optimizer import optimize
from .workflow_schema import validate


def mode():
    return current_app.config["AI_MODE"]


def gemini_enabled():
    return mode() in ("hybrid", "gemini_fallback") and bool(current_app.config.get("GEMINI_API_KEY"))


def classify(prompt):
    return infer(prompt, current_app.config["ML_CONFIDENCE_THRESHOLD"])


def record(actor, request_type, start, engine="local", status="success", classification=None, fallback=False):
    classification = classification or {}
    row = MLProcessingLog(actor_id=actor.id if actor is not None else None, request_type=request_type,
                          engine=engine, model_version=(current_app.config["GEMINI_MODEL"] if engine == "gemini"
                            else classification.get("model_version")), duration_ms=round((perf_counter() - start) * 1000),
                          confidence=classification.get("confidence"), status=status,
                          category=classification.get("category"), fallback=fallback)
    db.session.add(row)
    db.session.commit()
    return row.id


def complete(actor, kind, start, result, engine="local", status="success", classification=None, fallback=False):
    key = record(actor, kind, start, engine, status, classification, fallback)
    return {"request_id": key, "source": engine, "mode": mode(), "status": status, **result}


def fallback_graph(actor, kind, start, prompt, classification, existing=None):
    if not gemini_enabled():
        return complete(actor, kind, start, {"error": "Gemini fallback needs GEMINI_API_KEY in the backend environment.",
                        "classification": classification}, status="unavailable", classification=classification), 503
    try:
        graph, issues = ai_service.generate(prompt, existing) if existing is not None else ai_service.generate(prompt)
    except HTTPException as exc:
        result = complete(actor, kind, start, {"error": exc.description, "classification": classification},
                          "gemini", "failed", classification, True)
        return result, exc.code
    result = complete(actor, kind, start, {"definition": graph, "errors": issues, "classification": classification,
                      "validation": {"valid": not issues, "errors": issues}}, "gemini",
                      "failed" if issues else "success", classification, True)
    return result, 422 if issues else 200


def generate(actor, prompt, selected=None):
    start = perf_counter()
    classification = classify(prompt)
    if selected in CATEGORIES:
        classification.update(category=selected, category_name=CATEGORIES[selected][0], basis="user_selection", confidence=None)
    ambiguous = len(classification["matched_categories"]) > 1 and not selected
    unsupported = UNSUPPORTED.search(prompt)
    if classification["category"] and not unsupported and not ambiguous:
        graph, issues, spec = compose(prompt, classification["category"])
        result = complete(actor, "generate_workflow", start, {
            "definition": graph if not issues else None, "errors": issues, "classification": classification,
            "requirements": spec, "validation": {"valid": not issues, "errors": issues},
        }, status="failed" if issues else "success", classification=classification)
        return result, 422 if issues else 200
    if not ambiguous and (unsupported or mode() == "gemini_fallback") and mode() in ("hybrid", "gemini_fallback"):
        return fallback_graph(actor, "generate_workflow", start, prompt, classification)
    message = ("This request needs a workflow capability beyond the local composer. Simplify the request or enable Gemini fallback."
               if unsupported else "Choose one workflow category or describe the intake and which review it needs.")
    result = complete(actor, "generate_workflow", start, {"error": message, "classification": classification,
                      "choices": [{"id": key, "name": display} for key, (display, _) in CATEGORIES.items()]},
                      status="clarification", classification=classification)
    return result, 422


def local_modify(base, prompt):
    graph = deepcopy(base)
    text = prompt.casefold()
    if re.search(r"\boptimi[sz]e\b|missing notification|missing rejection", text):
        return optimize(graph)["proposal"]
    title = re.search(r"\brename (?:the )?(?:workflow )?(?:to\s+)?[\"']?([^.;\"']{3,100})", prompt, re.I)
    if title:
        graph["name"] = title.group(1).strip()
        return graph
    if "threshold" in text or "escalat" in text or "minimum" in text or "capacity" in text:
        limit = extracted_number(text, [r"(?:to|of|=|above|over|at least|minimum|capacity)\s+" + NUMBER,
                                        NUMBER + r"\s+(?:days|seats|percent)"])
        form = next((node for node in graph["nodes"] if node["type"] == "FORM"), None)
        if form and limit is not None:
            policy = form["config"].get("policy")
            if not policy:
                return None
            if "capacity" in text and policy.get("category") == "event" and 1 <= limit <= 100000 and limit.is_integer():
                policy["capacity"] = int(limit)
                return graph
            if "semester" in text and 1 <= limit <= 12 and limit.is_integer():
                policy["minimum_semester"] = int(limit)
                return graph
            if ("marks" in text or "percentage" in text) and limit <= 100:
                policy["minimum_marks"] = limit
                return graph
            for node in graph["nodes"]:
                if node["type"] == "CONDITION" and node["config"].get("variable") in ("duration_days", "policy.amount"):
                    node["config"]["value"] = limit
                    policy["escalation_threshold"] = limit
                    return graph
    delay = extracted_number(text, [NUMBER + r"\s*(?:-\s*)?seconds?"])
    if "delay" in text and delay and delay.is_integer() and delay <= 2592000 and "opt_delay" not in {node["id"] for node in graph["nodes"]}:
        form = next((node for node in graph["nodes"] if node["type"] == "FORM"), None)
        incoming = next((edge for edge in graph["edges"] if form and edge["source"] == form["id"]), None)
        if incoming:
            old = incoming["target"]
            incoming["target"] = "opt_delay"
            graph["nodes"].append(dict(id="opt_delay", type="DELAY", label="Wait before processing", config={"seconds": int(delay)},
                                       position={"x": form["position"]["x"] + 190, "y": form["position"]["y"] + 105}))
            graph["edges"].append(dict(id="opt_delay_edge", source="opt_delay", target=old))
            return graph
    return None


def modify(actor, prompt, base):
    start = perf_counter()
    candidate = local_modify(base, prompt)
    if candidate:
        graph, issues = validate(candidate)
        if not issues:
            return complete(actor, "modify_workflow", start, {"definition": graph}), 200
    if mode() in ("hybrid", "gemini_fallback"):
        return fallback_graph(actor, "modify_workflow", start, prompt, {}, base)
    return complete(actor, "modify_workflow", start, {"error": "Try renaming the workflow, adjusting a threshold, adding a timed delay, or requesting optimization."},
                    status="clarification"), 422


def assist(actor, question, application_id=None, workflow=None, history=None):
    start = perf_counter()
    intent = classify(question).get("intent_prediction") or {}
    try:
        result = answer(actor, question, application_id)
    except HTTPException as exc:
        return complete(actor, "assistant", start, {"error": exc.description}, status="failed"), exc.code
    if result:
        return complete(actor, "assistant", start, result, status="clarification" if result.get("clarification") else "success",
                        classification=intent), 200
    if workflow and re.search(r"\b(reject|approve|steps?|nodes?|branch|optimi[sz]e)\w*\b", question, re.I):
        nodes = {node["id"]: node["label"] for node in workflow["nodes"]}
        links = [edge for edge in workflow["edges"] if edge["branch"] in ("approved", "rejected")]
        transitions = [{"stage": nodes.get(edge["source"]), "decision": edge["branch"], "next": nodes.get(edge["target"])} for edge in links]
        return complete(actor, "assistant", start, {"answer": "These are the configured approval transitions for this draft.",
                                                   "records": transitions, "basis": "workflow_definition"}), 200
    # Only general, non-record questions may leave the instance through the dashboard assistant.
    data_question = re.search(r"\b(application|student|purchase|pending|capacity|registrations?|event|records?|department|how many|count)\w*\b", question, re.I)
    if gemini_enabled() and actor.role == "ADMIN" and (workflow or not data_question):
        try:
            result = ai_service.explain(question, {"workflow": workflow, "previous_turns": history or []} if workflow else {}, "Explain workflow design using general guidance. Do not invent records.")
        except HTTPException as exc:
            return complete(actor, "assistant", start, {"error": exc.description}, "gemini", "failed", fallback=True), exc.code
        return complete(actor, "assistant", start, result, "gemini", fallback=True), 200
    return complete(actor, "assistant", start, {"answer": "Try asking for pending requests, incomplete applications, duplicate warnings, or an application tracking ID.",
                                               "records": [], "clarification": True}, status="clarification"), 200


def draft_notification(actor, prompt):
    start = perf_counter()
    text = prompt.casefold()
    if not UNSUPPORTED.search(text):
        templates = {
            "approved": ("Application approved", "Your application has been approved. Open FlowPilot for the decision and any remarks."),
            "rejected": ("Application decision", "Your application was rejected. Open FlowPilot to review the reason and next steps."),
            "correction": ("Action required", "Please open your application and update the requested information."),
            "completed": ("Workflow completed", "Your workflow has completed. Its final status is {{status}}."),
        }
        template = next((item for key, item in templates.items() if key in text), None)
        if template:
            title, message = template
            return complete(actor, "draft_notification", start, {"title": title, "message": message}), 200
    if not gemini_enabled():
        return complete(actor, "draft_notification", start, {"error": "Describe an approval, rejection, correction, or completion notification for local drafting."},
                        status="clarification"), 422
    try:
        draft = ai_service.draft_notification(prompt)
    except HTTPException as exc:
        return complete(actor, "draft_notification", start, {"error": exc.description}, "gemini", "failed", fallback=True), exc.code
    return complete(actor, "draft_notification", start, draft, "gemini", fallback=True), 200


def explain_failure(actor, step, message):
    start = perf_counter()
    if "approver" in message.casefold():
        return complete(actor, "explain_error", start, {"answer": f"{step} stopped because the configured assignment has no matching active reviewer. Restore an eligible account or group member, then retry the saved step."}), 200
    if "connection" in message.casefold():
        return complete(actor, "explain_error", start, {"answer": f"{step} has no route for its current outcome. Review the workflow's saved version and compare it with the current draft."}), 200
    if gemini_enabled():
        try:
            result = ai_service.explain("Explain this recorded workflow error.", {"step": step, "error": message},
                                        "Give safe checks before retrying. Keep unknown causes separate from observed errors.")
        except HTTPException as exc:
            return complete(actor, "explain_error", start, {"error": exc.description}, "gemini", "failed", fallback=True), exc.code
        return complete(actor, "explain_error", start, result, "gemini", fallback=True), 200
    return complete(actor, "explain_error", start, {"answer": f"{step} reported: {message} Review its configuration and the preceding execution log before retrying."}), 200
