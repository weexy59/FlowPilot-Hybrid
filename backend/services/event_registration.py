from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import EventInventory, EventRegistration, Workflow, WorkflowVersion
from .workflow_schema import form_of
from .workflow_policies import policy_for


def event_key(data):
    return " ".join(str(data.get("event", "")).casefold().split())


def inventory(workflow_id, key):
    return db.session.scalar(db.select(EventInventory).filter_by(workflow_id=workflow_id, event_key=key))


def allocate(application, execution):
    policy = policy_for(form_of(execution.version.definition), application.data)
    key, capacity = event_key(application.data), policy["capacity"]
    workflow = db.session.get(Workflow, execution.workflow_id)
    active_version = db.session.get(WorkflowVersion, workflow.published_version_id) if workflow.published_version_id else None
    current_form = form_of(active_version.definition) if active_version else {}
    current_policy = policy_for(current_form, application.data)
    relevant = any(field["name"] == "event" and any(event_key({"event": choice}) == key for choice in field["options"])
                   for field in current_form.get("fields", []))
    active_limit = current_policy.get("capacity") if relevant else None
    effective_limit = min(capacity, active_limit) if active_limit else capacity
    current = inventory(execution.workflow_id, key)
    if current is None:
        try:
            with db.session.begin_nested():
                current = EventInventory(workflow_id=execution.workflow_id, event_key=key, capacity=active_limit or capacity)
                db.session.add(current)
                db.session.flush()
        except IntegrityError:
            current = inventory(execution.workflow_id, key)
    try:
        with db.session.begin_nested():
            registration = EventRegistration(inventory_id=current.id, application_id=application.id,
                                             student_id=application.student_id, status="WAITLISTED")
            db.session.add(registration)
            db.session.flush()
            if active_limit and current.capacity != active_limit:
                db.session.execute(update(EventInventory).where(EventInventory.id == current.id).values(capacity=active_limit))
            claimed = db.session.execute(update(EventInventory).where(
                EventInventory.id == current.id, EventInventory.seats_taken < EventInventory.capacity,
                EventInventory.seats_taken < effective_limit,
            ).values(seats_taken=EventInventory.seats_taken + 1))
            if claimed.rowcount:
                registration.status = "CONFIRMED"
    except IntegrityError:
        prior = db.session.scalar(db.select(EventRegistration).filter_by(inventory_id=current.id, student_id=application.student_id))
        if prior is None:
            raise
        return prior.status if prior.application_id == application.id else "DUPLICATE"
    return registration.status
