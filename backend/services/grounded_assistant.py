import re
from collections import Counter

from ..extensions import db
from ..models import Application, ApplicationAnalysis, Approval, EventInventory, WorkflowExecution
from .event_registration import event_key
from .workflow_policies import policy_for
from .workflow_schema import form_of


def accessible(actor):
    from ..routes.auth import REVIEW_ROLES
    from ..routes.operations import assignment
    query = db.select(Application)
    if actor.role == "STUDENT":
        return query.where(Application.student_id == actor.id)
    if actor.role in REVIEW_ROLES:
        return query.where(Application.execution_id.in_(db.select(Approval.execution_id).where(assignment(actor))))
    return query


def answer(actor, question, application_id=None):
    text = question.casefold()
    if application_id or re.search(r"\b(why|explain)\b.*\bpriority\b", text):
        key = application_id or next(iter(re.findall(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", text)), None)
        if not key:
            return {"answer": "Enter the application tracking ID so I can find its saved analysis.", "clarification": True}
        from ..routes.operations import get_application
        from .application_intelligence_service import latest, present
        row = get_application(actor, key)
        analysis = present(latest(row.id), student=actor.role == "STUDENT")
        if not analysis:
            return {"answer": "This application has no saved analysis yet.", "records": []}
        if actor.role == "STUDENT":
            return {"answer": f"The saved completeness check scored this application {analysis['completeness_score']}%.",
                    "records": [analysis], "basis": "validation"}
        prediction = analysis["predicted_priority"] or "unavailable"
        reasons = " ".join(analysis["explanation"])
        return {"answer": f"The saved prediction is {prediction}. The rules-based score is {analysis['priority_score']}/100. {reasons}",
                "records": [analysis], "basis": "stored_prediction"}
    if re.search(r"\b(capacity|seats|waitlist|registrations?)\b", text) and re.search(r"\b(events?|registrations?|seats)\b", text):
        if actor.role != "ADMIN":
            return None
        inventory = db.session.scalars(db.select(EventInventory).order_by(EventInventory.event_key)).all()
        from ..models import EventRegistration, Workflow, WorkflowVersion
        published = db.session.scalars(db.select(Workflow).filter_by(status="PUBLISHED")).all()
        configured = {}
        for workflow in published:
            version = db.session.get(WorkflowVersion, workflow.published_version_id)
            form = form_of(version.definition)
            policy = form.get("policy") or {}
            if policy.get("category") != "event":
                continue
            for field in form["fields"]:
                if field["name"] == "event":
                    for name in field["options"]:
                        configured[(workflow.id, event_key({"event":name}))] = {"event": name, "workflow": workflow.name,
                            "capacity": policy_for(form, {"event":name}).get("capacity"), "confirmed": 0, "waitlisted": 0}
        for row in inventory:
            waitlisted = db.session.scalar(db.select(db.func.count()).select_from(EventRegistration).filter_by(inventory_id=row.id, status="WAITLISTED"))
            item = configured.setdefault((row.workflow_id, row.event_key), {"event": row.event_key, "workflow_id": row.workflow_id,
                "capacity": row.capacity, "confirmed": 0, "waitlisted": 0})
            item.update(confirmed=row.seats_taken, waitlisted=waitlisted, capacity=min(row.capacity, item["capacity"] or row.capacity))
        rows = list(configured.values())
        if re.search(r"(?:at|reached|full|sold out)\s+(?:its\s+)?capacity|events? (?:are )?full", text):
            rows = [row for row in rows if row["capacity"] is not None and row["confirmed"] >= row["capacity"]]
        return {"answer": f"{len(rows)} event cohorts match your capacity or registration question.",
                "records": rows[:25], "count": len(rows), "basis": "database"}
    wants_incomplete = any(word in text for word in ("incomplete", "missing", "correction"))
    wants_duplicate = "duplicate" in text
    wants_threshold = "purchase" in text and any(word in text for word in ("threshold", "exceed", "above"))
    wants_pending = "pending" in text
    priority = next((item.upper() for item in ("critical", "high", "medium", "low")
                     if re.search(r"\b" + item + r"\b", text)), None)
    if not any((wants_incomplete, wants_duplicate, wants_threshold, wants_pending, priority)):
        if "what can" in text or "help" in text:
            return {"answer": "Ask about pending requests, incomplete applications, duplicates, critical priority, purchase thresholds or event capacity.",
                    "records": [], "basis": "local_help"}
        return None
    if actor.role == "STUDENT" and (priority or wants_duplicate or wants_threshold or "department" in text):
        return {"answer": "Open your application for status and completeness details.", "records": [], "basis": "local_help"}
    query = accessible(actor)
    if wants_pending:
        query = query.where(Application.status.in_(["PENDING", "NEEDS_CORRECTION"]))
    if wants_incomplete:
        query = query.where(Application.status == "NEEDS_CORRECTION")
    rows = db.session.scalars(query.order_by(Application.created_at.desc())).all()
    result, departments = [], Counter()
    for row in rows:
        form = form_of(row.execution.version.definition)
        policy = form.get("policy") or {}
        if "leave" in text and policy.get("category") != "leave" and form.get("category") != "Leave":
            continue
        from .application_intelligence_service import latest
        analysis = latest(row.id) if wants_incomplete or wants_duplicate or priority else None
        if priority and (not analysis or analysis.predicted_priority != priority):
            continue
        if wants_duplicate and (not analysis or not any("DUPLICATE" in flag["type"] for flag in analysis.anomaly_flags)):
            continue
        if wants_threshold:
            context = row.execution.context.get("policy", {})
            threshold = policy.get("escalation_threshold")
            if policy.get("category") != "purchase" or threshold is None or context.get("amount", 0) <= threshold:
                continue
        department = row.student.department or "Unassigned"
        departments[department] += 1
        record = {"application_id": row.id, "workflow": row.execution.version.definition["name"], "status": row.status}
        if actor.role != "STUDENT" and analysis:
            record["predicted_priority"] = analysis.predicted_priority
            record["completeness"] = analysis.completeness_score
            if wants_duplicate:
                record["duplicate_flags"] = [item["type"] for item in analysis.anomaly_flags if "DUPLICATE" in item["type"]]
        if actor.role != "STUDENT" and wants_threshold:
            record.update(amount=context["amount"], threshold=threshold)
        if wants_incomplete:
            record["missing_fields"] = analysis.missing_fields if analysis else []
        result.append(record)
    if wants_incomplete and "attention" in text and actor.role != "STUDENT":
        ranking = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, None: 4}
        result.sort(key=lambda row: (ranking.get(row.get("predicted_priority"), 4), row.get("completeness", 100)))
    if "department" in text and actor.role != "STUDENT":
        result = [{"department": key, "applications": total} for key, total in departments.most_common()]
    return {"answer": f"{len(result)} matching {'departments' if 'department' in text else 'applications'} in your accessible records.",
            "records": result[:25], "count": len(result), "basis": "stored_prediction" if priority else "database",
            "limited_to": 25}
