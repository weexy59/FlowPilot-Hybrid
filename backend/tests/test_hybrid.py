from copy import deepcopy
from datetime import date, timedelta

import pytest

from backend.extensions import db
from backend.ml.local_models import NAMES, load
from backend.ml.text_data import CATEGORIES, category_rows
from backend.models import Application, ApplicationFeatureSnapshot, EventInventory, EventRegistration, User, WorkflowVersion
from backend.services import ai_service, local_workflows
from backend.services.workflow_schema import form_of, validate
from backend.tests.test_flowpilot import PDF, app, client, decide, get_pending, login


PROMPTS = {
    "leave": "Create a student leave application workflow where faculty approves leaves up to three days and HOD approval is required for longer leaves.",
    "admission": "Create a student admission workflow, minimum marks of 60 percent.",
    "event": "Generate event registration with duplicate detection, capacity of 1, and confirmation.",
    "purchase": "Create a purchase request and escalate purchases over 500.",
    "club": "Create a club membership workflow for robotics. Minimum semester 2.",
    "scholarship": "Build a scholarship application.",
    "internship": "Build an internship application.",
    "equipment": "Design an equipment request for borrowing cameras.",
    "grievance": "Create a grievance submission workflow.",
    "document": "Build a document verification workflow.",
    "general": "Create a general approval workflow.",
    "custom": "Create a custom workflow named Workshop Mentors.",
}


def generate(client, admin, key):
    response = client.post("/api/ml/generate-workflow", headers=admin, json={"prompt": PROMPTS[key]})
    assert response.status_code == 201, response.json
    assert response.json["source"] == "local"
    assert response.json["classification"]["category"] == key
    assert response.json["validation"]["valid"]
    return response.json["workflow"]


def publish(client, admin, draft):
    workflow_url = f"/api/workflows/{draft['id']}"
    record = client.get(workflow_url, headers=admin).json["workflow"]
    graph = {**record["definition"], "description": "Validated hybrid workflow"}
    edited = client.put(workflow_url, headers=admin, json={"revision": record["revision"], "definition": graph})
    assert edited.status_code == 200, edited.json
    response = client.post(workflow_url + "/publish", headers=admin, json={"revision": edited.json["workflow"]["revision"]})
    assert response.status_code == 200, response.json
    return response.json["workflow"]


def submit(client, student, workflow, answers, files=None):
    response = client.post("/api/forms/submit", headers=student, json={"workflow_id": workflow["id"],
                           "version_id": workflow["version_id"], "answers": answers, "files": files or {}})
    assert response.status_code == 201, response.json
    return response.json["application"]


def answers(key):
    tomorrow = date.today() + timedelta(days=1)
    common = {"email": "student@flowpilot.test", "department": "CSE", "semester": 4}
    return {
        "leave": {**common, "student_name": "Rahul Sharma", "usn": "USN-1", "section": "B", "leave_type": "Medical",
                  "start_date": tomorrow.isoformat(), "end_date": (tomorrow + timedelta(days=4)).isoformat(), "reason": "Urgent appointment"},
        "event": {**common, "name": "Rahul Sharma", "usn": "USN-1", "phone": "9999999999", "event": "Main event"},
        "admission": {"name": "Rahul Sharma", "email": common["email"], "phone": "9999999999",
                      "academic_details": "Completed school", "qualification": "12th grade", "marks": 85, "course": "CSE"},
        "purchase": {"name": "Rahul Sharma", "department": "CSE", "item": "Projector supplies", "quantity": 3,
                     "cost": 210, "reason": "Urgent replacement", "vendor": "Campus shop"},
        "club": {"student_name": "Rahul Sharma", "usn": "USN-1", "department": "CSE", "semester": 4,
                 "club": "Robotics", "interests": "Design", "experience": "Beginner", "reason": "Learn"},
    }[key]


def finish(client, actor, key, verb="approve"):
    pending = get_pending(client, actor, key)
    assert pending is not None, key
    response = decide(client, actor, pending, verb=verb)
    assert response.status_code == 200, response.json


@pytest.mark.parametrize("key", PROMPTS)
def test_all_categories_compose_without_gemini(client, monkeypatch, key):
    monkeypatch.setattr(ai_service, "generate", lambda *args: pytest.fail("Gemini should not be called"))
    draft = generate(client, login(client), key)
    assert not validate(draft["definition"])[1]
    assert form_of(draft["definition"])["policy"]["category"] == key


@pytest.mark.parametrize("key", ["leave", "admission", "purchase", "club", "event"])
def test_primary_workflows_generate_publish_execute(client, key):
    admin, student, faculty, hod = (login(client, role) for role in ("admin", "student", "faculty", "hod"))
    workflow = publish(client, admin, generate(client, admin, key))
    application = submit(client, student, workflow, answers(key), {"document": PDF} if key == "admission" else None)
    key_id = application["id"]
    assert application["execution_status"] == "WAITING_FOR_APPROVAL"
    finish(client, admin if key == "admission" else faculty, key_id)
    if key in ("leave", "purchase"):
        mid = client.get(f"/api/student/applications/{key_id}", headers=student).json["application"]
        assert mid["execution_status"] == "WAITING_FOR_APPROVAL"
        finish(client, hod if key == "leave" else admin, key_id)
    final = client.get(f"/api/student/applications/{key_id}", headers=student).json["application"]
    assert final["execution_status"] == "COMPLETED"
    assert final["status"] == ("CONFIRMED" if key == "event" else "APPROVED")
    logs = client.get(f"/api/executions/{final['execution_id']}/logs?per_page=100", headers=admin).json["items"]
    assert any(row["action"] == "EXECUTION_COMPLETED" for row in logs)


def test_event_capacity_waitlist_and_duplicate(client, app):
    admin, student, faculty = (login(client, role) for role in ("admin", "student", "faculty"))
    workflow = publish(client, admin, generate(client, admin, "event"))
    first = submit(client, student, workflow, answers("event"))
    finish(client, faculty, first["id"])
    second = submit(client, student, workflow, answers("event"))
    finish(client, faculty, second["id"])
    assert client.get(f"/api/student/applications/{second['id']}", headers=student).json["application"]["status"] == "DUPLICATE"
    other = client.post("/api/auth/register", json={"email":"other@flowpilot.test","password":"demo-password123","name":"Other Student"})
    assert other.status_code == 201
    token = client.post("/api/auth/login", json={"email":"other@flowpilot.test","password":"demo-password123"}).json["token"]
    third = submit(client, {"Authorization": "Bearer " + token}, workflow, {**answers("event"), "usn": "USN-2"})
    finish(client, faculty, third["id"])
    with app.app_context():
        row = db.session.get(Application, third["id"])
        assert row.status == "WAITLISTED"
        inventory = db.session.scalar(db.select(EventInventory))
        assert inventory.seats_taken == 1 and inventory.capacity == 1
        assert db.session.scalar(db.select(db.func.count()).select_from(EventRegistration)) == 2
    assist = client.post("/api/ml/assistant", headers=admin, json={"question":"Which events have reached capacity?"})
    assert assist.json["records"][0]["confirmed"] == 1 and assist.json["records"][0]["waitlisted"] == 1
    assert client.post("/api/ml/assistant", headers=student, json={"question":"Which events have reached capacity?"}).json["records"] == []


def test_local_assistant_annotations_and_analysis_scope(client):
    admin, student, faculty = (login(client, role) for role in ("admin", "student", "faculty"))
    workflow = publish(client, admin, generate(client, admin, "admission"))
    intake = submit(client, student, workflow, answers("admission"))
    assert intake["status"] == "NEEDS_CORRECTION"
    key = intake["id"]
    assert intake["analysis"]["missing_documents"] == ["document"]
    query = {"question": "Which incomplete applications require immediate attention?"}
    for role in (admin, student):
        response = client.post("/api/ml/assistant", headers=role, json=query)
        assert response.status_code == 200 and any(row["application_id"] == key for row in response.json["records"])
    assert not client.post("/api/ml/assistant", headers=faculty, json=query).json["records"]
    assert client.post("/api/ml/predict-priority", headers=student, json={"application_id":key}).status_code == 403
    notes = client.post(f"/api/ml/applications/{key}/review", headers=admin, json={"flags_reviewed": True, "priority_override":"HIGH", "notes":"Check document correction"})
    assert notes.status_code == 201
    assert client.get(f"/api/ml/applications/{key}/review", headers=admin).json["items"][0]["priority_override"] == "HIGH"
    assert client.get(f"/api/ml/applications/{key}/review", headers=student).status_code == 403
    assert client.post("/api/ml/detect-anomalies", headers=admin, json={"application_id":key}).json["analysis"]["anomaly_flags"]


def test_optimization_proposes_valid_changes_without_mutation(client):
    admin = login(client)
    graph = generate(client, admin, "purchase")["definition"]
    candidate = deepcopy(graph)
    candidate["nodes"] = [row for row in candidate["nodes"] if row["id"] != "notify"]
    candidate["edges"] = [row for row in candidate["edges"] if row["source"] != "notify"]
    for row in candidate["edges"]:
        if row["target"] == "notify":
            row["target"] = "end"
    result = client.post("/api/ml/optimize-workflow", headers=admin, json={"definition": candidate})
    assert result.status_code == 200
    assert any(issue["code"] == "NO_NOTIFICATION" for issue in result.json["issues"])
    assert not validate(result.json["proposal"])[1]
    assert len(result.json["proposal"]["nodes"]) > len(candidate["nodes"])


def test_clarification_modes_and_fallback(client, app, monkeypatch):
    admin = login(client)
    app.config["AI_MODE"] = "gemini_disabled"
    ambiguous = client.post("/api/ml/generate-workflow", headers=admin, json={"prompt": "Build a leave and purchase request workflow"})
    assert ambiguous.status_code == 422 and ambiguous.json["status"] == "clarification"
    unsupported = {"prompt":"Create a purchase workflow with a webhook"}
    monkeypatch.setattr(ai_service, "generate", lambda *args: pytest.fail("Gemini is disabled"))
    assert client.post("/api/ml/generate-workflow", headers=admin, json=unsupported).status_code == 422
    app.config["AI_MODE"] = "local_only"
    assert generate(client, admin, "leave")
    app.config["AI_MODE"] = "hybrid"
    app.config["GEMINI_API_KEY"] = "mock-only"
    graph = local_workflows.compose("purchase", "purchase")[0]
    monkeypatch.setattr(ai_service, "generate", lambda *args: (graph, []))
    response = client.post("/api/ml/generate-workflow", headers=admin, json=unsupported)
    assert response.status_code == 201 and response.json["source"] == "gemini"
    counts = client.get("/api/ml/statistics", headers=admin).json
    assert counts["fallbacks"] == 1 and counts["generated"]["local"] == 1
    assert client.get("/api/ml/history?engine=gemini", headers=admin).json["items"][0]["fallback"]


def test_model_artifacts_metrics_and_missing_model(client, monkeypatch):
    assert len(category_rows()) >= 500
    admin = login(client)
    assert all(load(name) for name in NAMES)
    metrics = client.get("/api/ml/model-metrics", headers=admin).json["models"]
    assert len(metrics) == 4 and metrics["workflow_category"]["samples"] >= 500
    assert metrics["anomaly"]["test"]["confusion_matrix"]
    monkeypatch.setattr(local_workflows, "prediction", lambda *args: None)
    response = client.post("/api/ml/generate-workflow", headers=admin, json={"prompt":"Create a student leave workflow"})
    assert response.status_code == 201 and response.json["classification"]["model_version"] is None
    assert client.get("/api/ml/history", headers=login(client, "student")).status_code == 403


def test_quota_and_timeout_are_logged(client, app, monkeypatch):
    from flask import abort
    admin = login(client)
    app.config["AI_MODE"] = "hybrid"
    app.config["GEMINI_API_KEY"] = "mock-only"
    for status in (429, 502, 504):
        def fail(*args):
            abort(status, "Provider request failed")
        monkeypatch.setattr(ai_service, "generate", fail)
        response = client.post("/api/ml/generate-workflow", headers=admin, json={"prompt":"Create a purchase workflow using a webhook"})
        assert response.status_code == status and response.json["source"] == "gemini"
    data = client.get("/api/ml/statistics", headers=admin).json
    assert data["status_counts"]["failed"] == 3


def test_choice_rules_and_ineligible_notification(client):
    admin, student, faculty = (login(client, role) for role in ("admin", "student", "faculty"))
    response = client.post("/api/ml/generate-workflow", headers=admin, json={
        "prompt": "Build a club membership workflow. Club options: Robotics, Debate. Robotics requires semester 5.",
    })
    assert response.status_code == 201, response.json
    spec = response.json["requirements"]
    assert spec["policy"]["choice_rules"]["Robotics"]["minimum_semester"] == 5
    workflow = publish(client, admin, response.json["workflow"])
    first = submit(client, student, workflow, answers("club"))
    review = get_pending(client, faculty, first["id"])
    assert review["stage"] == "exception_review"
    assert any(flag["type"] == "ELIGIBILITY_REVIEW" for flag in review["analysis"]["anomaly_flags"])
    finish(client, faculty, first["id"], verb="reject")
    assert client.get(f"/api/student/applications/{first['id']}", headers=student).json["application"]["status"] == "REJECTED"

    response = client.post("/api/ml/generate-workflow", headers=admin, json={
        "prompt": "Create event registration capacity of 4, minimum semester 5.",
    })
    assert response.status_code == 201, response.json
    event = publish(client, admin, response.json["workflow"])
    second = submit(client, student, event, answers("event"))
    assert second["status"] == "INELIGIBLE" and second["execution_status"] == "COMPLETED"
    assert get_pending(client, faculty, second["id"]) is None


def test_invalid_key_is_sanitized_and_local_operations_continue(client, app, monkeypatch):
    from google.genai import errors

    class RejectedClient:
        def __init__(self, **kwargs):
            self.models = self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def generate_content(self, **kwargs):
            raise errors.ClientError(403, {"error": {"message": "DO_NOT_ECHO_PROVIDER_DETAILS", "status": "PERMISSION_DENIED"}})

    admin = login(client)
    app.config.update(AI_MODE="gemini_fallback", GEMINI_API_KEY="mock-only")
    monkeypatch.setattr(ai_service.genai, "Client", RejectedClient)
    response = client.post("/api/ml/generate-workflow", headers=admin, json={"prompt": "Create purchase approval with a webhook"})
    assert response.status_code == 502
    assert "DO_NOT_ECHO_PROVIDER_DETAILS" not in response.get_data(as_text=True)
    assert response.json["source"] == "gemini"
    assert generate(client, admin, "purchase")


def test_local_notification_preview_and_model_admin_permissions(client, app, monkeypatch):
    app.config["AI_MODE"] = "gemini_disabled"
    admin, faculty = login(client), login(client, "faculty")
    monkeypatch.setattr(ai_service, "draft_notification", lambda *_: pytest.fail("Local notification must stay offline"))
    response = client.post("/api/ai/draft-notification", headers=admin, json={"prompt":"Tell the student their request was approved."})
    assert response.status_code == 200 and response.json["source"] == "local"
    assert client.post("/api/ml/retrain", headers=faculty).status_code == 403
    assert client.get("/api/ml/model-metrics", headers=faculty).status_code == 403
    assert client.get("/api/ml/workflow-issues", headers=admin).status_code == 200


def test_concurrent_event_review_cannot_overbook(client, app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    admin, student, faculty = (login(client, role) for role in ("admin", "student", "faculty"))
    workflow = publish(client, admin, generate(client, admin, "event"))
    registration = dict(email="parallel@flowpilot.test", password="demo-password123", name="Parallel Student")
    assert client.post("/api/auth/register", json=registration).status_code == 201
    token = client.post("/api/auth/login", json=registration).json["token"]
    first = submit(client, student, workflow, answers("event"))
    second = submit(client, {"Authorization":"Bearer " + token}, workflow, {**answers("event"), "usn":"USN-2"})
    ids = [get_pending(client, faculty, row["id"])["id"] for row in (first, second)]
    start = Barrier(2)

    def review(key):
        with app.test_client() as worker:
            start.wait(timeout=8)
            response = worker.post(f"/api/approvals/{key}/approve", headers=faculty, json={"remarks":"Reviewed"})
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(review, ids)) == [200, 200]
    with app.app_context():
        assert {db.session.get(Application, row["id"]).status for row in (first, second)} == {"CONFIRMED", "WAITLISTED"}
        assert db.session.scalar(db.select(EventInventory)).seats_taken == 1
