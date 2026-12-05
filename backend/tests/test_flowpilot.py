import json
from datetime import date, timedelta
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

import pytest
from flask_jwt_extended import create_access_token, decode_token
from httpx import ConnectError, ReadTimeout, Request, Response

from backend.app import create_app
from backend.extensions import db
from backend.manage import PASSWORD, seed_demo, seed_templates
from backend.models import Approval, User, WorkflowExecution, now
from backend.routes.auth import ROLE_MISMATCH
from backend.services import ai_service, workflow_engine
from backend.services.templates import definitions
from backend.services.workflow_schema import validate

PDF = {"name": "note.pdf", "data": "JVBERi0xLjQKJSVFT0YK"}


@pytest.fixture
def app(tmp_path):
    application = create_app({
        "TESTING": True, "JWT_SECRET_KEY": "test-secret-key-long-enough-for-tests",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.sqlite'}", "GROQ_API_KEY": None,
    })
    with application.app_context():
        db.create_all()
        seed_templates()
        seed_demo()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, role="admin"):
    result = client.post("/api/auth/login", json={"email": f"{role}@flowpilot.test", "password": PASSWORD, "role": role.upper()})
    assert result.status_code == 200, result.json
    return {"Authorization": "Bearer " + result.json["token"]}


def get_workflow(client, auth, name="Student Leave Approval"):
    result = client.get("/api/workflows", headers=auth)
    return next(item for item in result.json["items"] if item["name"] == name)


def intake(client, student, workflow, *, days=2, files=True, invalid=False):
    start = date.today() + timedelta(days=1)
    result = client.post("/api/forms/submit", headers=student, json={
        "workflow_id": workflow["id"], "version_id": workflow["version_id"],
        "answers": {"student_name": "Rahul Sharma", "usn": "1BM24CS001", "department": "CSE",
                    "reason": "Urgent emergency appointment", "start_date": start.isoformat(),
                    "end_date": (start + timedelta(days=-1 if invalid else days - 1)).isoformat()},
        "files": {"supporting_document": PDF} if files else {},
    })
    assert result.status_code == 201, result.json
    return result.json["application"]


def get_pending(client, auth, application_id):
    result = client.get("/api/approvals/pending", headers=auth)
    assert result.status_code == 200, result.json
    return next((item for item in result.json["items"] if item["application_id"] == application_id), None)


def decide(client, faculty, row, verb="approve", remarks="Reviewed"):
    return client.post(f"/api/approvals/{row['id']}/{verb}", headers=faculty, json={"remarks": remarks})


def test_authentication_and_role_gates(client):
    registration = client.post("/api/auth/register", json={"name": "New Student", "email": "new@flowpilot.test",
                                                         "password": "test-password", "role": "ADMIN"})
    assert registration.status_code == 201
    assert registration.json["user"]["role"] == "STUDENT"
    duplicate = client.post("/api/auth/register", json={"name": "Test", "email": "new@flowpilot.test", "password": "test-password"})
    assert duplicate.status_code == 409
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": "new@flowpilot.test", "password": "wrong", "role": "STUDENT"}).status_code == 401
    student = login(client, "student")
    assert client.get("/api/auth/me", headers=student).json["user"]["name"] == "Rahul Sharma"
    assert client.post("/api/workflows", headers=student, json={}).status_code == 403
    assert client.get("/api/intelligence/model-metrics", headers=student).status_code == 403


@pytest.mark.parametrize("account,requested", [("student", "ADMIN"), ("faculty", "ADMIN"), ("admin", "STUDENT")])
def test_role_mismatch_issues_no_jwt(client, account, requested):
    response = client.post("/api/auth/login", json={
        "email": f"{account}@flowpilot.test", "password": PASSWORD, "role": requested,
    })
    assert response.status_code == 403
    assert response.json == {"error": ROLE_MISMATCH}


@pytest.mark.parametrize("role", ["admin", "student", "faculty", "hod"])
def test_session_claims_and_permissions(client, app, role):
    headers = login(client, role)
    account = client.get("/api/auth/me", headers=headers).json["user"]
    with app.app_context():
        claims = decode_token(headers["Authorization"].removeprefix("Bearer "))
        assert claims["role"] == account["role"] == role.upper()
        assert claims["sub"] == account["id"]
    assert client.get("/api/users", headers=headers).status_code == (200 if role == "admin" else 403)


@pytest.mark.parametrize("changes", [{"email": "invalid"}, {"password": ""}, {"role": None}, {"role": ["ADMIN"]}])
def test_login_validation(client, changes):
    credentials = {"email": "admin@flowpilot.test", "password": PASSWORD, "role": "ADMIN", **changes}
    assert client.post("/api/auth/login", json=credentials).status_code == 422


def test_account_changes_preserve_credentials_and_expire_permissions(client, app):
    admin = login(client)
    account = {"name": "New Reviewer", "email": "reviewer@flowpilot.test", "password": PASSWORD}
    assert client.post("/api/users", headers=admin, json={**account, "role": "FACULTY"}).status_code == 422
    created = client.post("/api/users", headers=admin, json={**account, "role": "FACULTY", "department": "ECE"})
    assert created.status_code == 201
    user_id = created.json["user"]["id"]
    endpoint = f"/api/users/{user_id}"
    faculty = client.post(
        "/api/auth/login", json={**account, "role": "FACULTY"},
    ).json["token"]
    with app.app_context():
        password_hash = db.session.get(User, user_id).password_hash
        expired = create_access_token(identity=user_id, additional_claims={"role": "FACULTY"}, expires_delta=timedelta(seconds=-60))
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401 and "expired" in response.json["error"]
    assert client.patch(endpoint, headers=admin, json={"role": "HOD", "department": "CSE"}).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {faculty}"}).status_code == 401
    result = client.post("/api/auth/login", json={**account, "role": "HOD"})
    assert result.status_code == 200 and result.json["user"]["id"] == user_id
    assert client.patch(endpoint, headers=admin, json={"active": False}).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + result.json["token"]}).status_code == 401
    with app.app_context():
        assert db.session.get(User, user_id).password_hash == password_hash


@pytest.mark.parametrize("verb,expected", [("approve", "APPROVED"), ("reject", "REJECTED")])
def test_decisions_persist_and_execute_both_paths(client, verb, expected):
    student, faculty, hod, admin = [login(client, role) for role in ("student", "faculty", "hod", "admin")]
    application = intake(client, student, get_workflow(client, student))
    key = application["id"]
    execution = f"/api/executions/{application['execution_id']}"
    assert application["execution_status"] == "WAITING_FOR_APPROVAL"
    assert get_pending(client, hod, key) is None
    row = get_pending(client, faculty, key)
    assert row and row["analysis"]["completeness_score"] == 100
    assert "anomaly_flags" not in application["analysis"]
    assert client.post(f"/api/approvals/{row['id']}/{verb}", headers=student, json={}).status_code == 403
    assert decide(client, admin, row, verb).status_code == 403
    if verb == "reject":
        assert decide(client, faculty, row, verb, "").status_code == 422
    assert decide(client, faculty, row, verb).status_code == 200
    assert decide(client, faculty, row, verb).status_code == 409
    result = client.get(f"/api/student/applications/{key}", headers=student).json["application"]
    assert result["status"] == expected
    assert result["history"][0]["remarks"] == "Reviewed"
    assert client.get(execution, headers=admin).json["execution"]["status"] == "COMPLETED"
    actions = {event["action"] for event in client.get(execution + "/logs?per_page=100", headers=admin).json["items"]}
    assert {"APPROVAL_DECIDED", "DATABASE_ACTION", "NOTIFICATION_CREATED", "EXECUTION_COMPLETED"} <= actions
    notes = client.get("/api/notifications", headers=student).json["items"]
    note = next(item for item in notes if item["execution_id"] == application["execution_id"] and item["title"] == f"Application {expected.lower()}")
    assert client.patch(f"/api/notifications/{note['id']}/read", headers=student).json["is_read"] is True
    assert client.patch(f"/api/notifications/{note['id']}/read", headers=faculty).status_code == 404
    file = client.get(f"/api/applications/{key}/files/supporting_document", headers=student)
    assert file.status_code == 200 and file.data.startswith(b"%PDF-")


def test_multistage_and_snapshot(client):
    student, faculty, hod, admin = [login(client, role) for role in ("student", "faculty", "hod", "admin")]
    workflow = get_workflow(client, student)
    application = intake(client, student, workflow, days=5)
    key = application["id"]
    endpoint = f"/api/workflows/{workflow['id']}"
    draft = client.get(endpoint, headers=admin).json["workflow"]
    changed = {**draft["definition"], "name": "Updated leave process"}
    saved = client.put(endpoint, headers=admin, json={"revision": draft["revision"], "definition": changed})
    assert saved.status_code == 200, saved.json
    assert client.put(endpoint, headers=admin, json={"revision": draft["revision"], "definition": changed}).status_code == 409
    assert get_workflow(client, student)["id"] == workflow["id"]
    published = client.post(endpoint + "/publish", headers=admin, json={"revision": saved.json["workflow"]["revision"]})
    assert published.status_code == 200, published.json
    assert get_workflow(client, student, "Updated leave process")["version_id"] != workflow["version_id"]
    assert decide(client, faculty, get_pending(client, faculty, key)).status_code == 200
    assert get_pending(client, faculty, key) is None
    next_stage = get_pending(client, hod, key)
    assert next_stage and next_stage["workflow"] == "Student Leave Approval"
    assert decide(client, hod, next_stage).status_code == 200
    assert client.get(f"/api/student/applications/{key}", headers=student).json["application"]["status"] == "APPROVED"


@pytest.mark.parametrize("legacy", [False, True])
def test_hod_scope_and_faculty_recommendations(client, app, legacy):
    student, faculty, hod, admin = (login(client, role) for role in ("student", "faculty", "hod", "admin"))
    workflow = get_workflow(client, student)
    if legacy:
        from backend.models import WorkflowVersion
        from sqlalchemy.orm.attributes import flag_modified

        with app.app_context():
            version = db.session.get(WorkflowVersion, workflow["version_id"])
            node = next(node for node in version.definition["nodes"] if node["id"] == "hod")
            node["config"].update(assigned_role="FACULTY", department="HOD")
            flag_modified(version, "definition")
            db.session.commit()
    other = {"name": "Other HOD", "email": "other-hod@flowpilot.test", "role": "HOD", "password": PASSWORD, "department": "ECE"}
    assert client.post("/api/users", headers=admin, json=other).status_code == 201
    other_token = client.post("/api/auth/login", json=other).json["token"]
    outsider = {"Authorization": f"Bearer {other_token}"}
    application = intake(client, student, workflow, days=5)
    key = application["id"]
    assert get_pending(client, hod, key) is None
    assert decide(client, faculty, get_pending(client, faculty, key), remarks="Recommend approval").status_code == 200
    assert get_pending(client, outsider, key) is None
    stage = get_pending(client, hod, key)
    assert stage
    endpoint = f"/api/approvals/{stage['id']}"
    assert client.get(endpoint, headers=outsider).status_code == 404
    assert decide(client, outsider, stage).status_code == 404
    assert client.get(f"/api/executions/{application['execution_id']}", headers=outsider).status_code == 404
    assert client.post("/api/ml/check-completeness", headers=outsider, json={"application_id": key}).status_code == 404
    detail = client.get(endpoint, headers=hod).json["approval"]
    assert detail["can_decide"]
    assert detail["application"]["history"][0]["remarks"] == "Recommend approval"
    assert decide(client, hod, stage).status_code == 200


@pytest.mark.parametrize("bad_dates", [False, True])
def test_correction_and_analysis_history(client, bad_dates):
    student, faculty, admin = [login(client, role) for role in ("student", "faculty", "admin")]
    application = intake(client, student, get_workflow(client, student), files=bad_dates, invalid=bad_dates)
    key = application["id"]
    assert application["execution_status"] == "WAITING_FOR_INPUT"
    assert get_pending(client, faculty, key) is None
    if bad_dates:
        result = client.get(f"/api/intelligence/application/{key}", headers=admin).json["items"][0]
        assert result["requires_review"]
        assert result["anomaly_flags"][0]["type"] == "DATE_INCONSISTENCY"
    else:
        assert application["analysis"]["missing_fields"] == ["supporting_document"]
    answers = {**application["answers"], "end_date": application["answers"]["start_date"]}
    answers.pop("supporting_document", None)
    response = client.post(f"/api/student/applications/{key}/resubmit", headers=student, json={
        "answers": answers, "files": {"supporting_document": PDF},
    })
    assert response.status_code == 200, response.json
    assert response.json["application"]["execution_status"] == "WAITING_FOR_APPROVAL"
    history = client.get(f"/api/intelligence/application/{key}", headers=student).json["items"]
    assert len(history) == 2 and history[0]["completeness_status"] == "COMPLETE"
    assert get_pending(client, faculty, key)


def test_groq_validation_draft_modify_and_publish(client, app, monkeypatch):
    app.config.update(GROQ_API_KEY="mock-only", GROQ_MODEL="test-model")
    admin = login(client)
    graph = definitions()[2][1]
    outputs = iter(["{}", json.dumps(graph), json.dumps({**graph, "name": "Revised purchase approval"})])
    def completion(url, *, headers, json, timeout):
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert headers["Authorization"] == "Bearer mock-only"
        assert json["model"] == "test-model" and json["response_format"] == {"type": "json_object"}
        assert json["messages"][0]["role"] == "system"
        return groq_response(url, next(outputs))

    monkeypatch.setattr(ai_service.httpx, "post", completion)
    response = client.post("/api/ai/generate-workflow", headers=admin, json={"prompt": "Build purchase approval with an external API"})
    assert response.status_code == 201, response.json
    workflow = response.json["workflow"]
    assert workflow["status"] == "DRAFT"
    modified = client.post("/api/ai/modify-workflow", headers=admin, json={"prompt": "Combine three separate reviewer queues", "workflow_id": workflow["id"]})
    assert modified.status_code == 200 and modified.json["definition"]["name"] == "Revised purchase approval"
    assert client.get(f"/api/workflows/{workflow['id']}", headers=admin).json["workflow"]["name"] == graph["name"]
    saved = client.put(f"/api/workflows/{workflow['id']}", headers=admin,
                       json={"revision": workflow["revision"], "definition": modified.json["definition"]})
    published = client.post(f"/api/workflows/{workflow['id']}/publish", headers=admin,
                            json={"revision": saved.json["workflow"]["revision"]})
    assert published.status_code == 200 and published.json["workflow"]["status"] == "PUBLISHED"


def groq_response(url, content):
    return Response(200, request=Request("POST", url),
                    json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]})


@pytest.mark.parametrize("failure,status", [
    (401, 502), (404, 502), (429, 429), (500, 502),
    (ReadTimeout, 504), (ConnectError, 502), ("", 502), ("{invalid", 502),
    ('{"title":"Notice","message":7}', 502),
])
def test_groq_transport_and_validation(client, app, monkeypatch, failure, status):
    app.config["GROQ_API_KEY"] = "mock-only"

    def failed(url, **_):
        request = Request("POST", url)
        if isinstance(failure, int):
            return Response(failure, request=request, text="provider diagnostics")
        if isinstance(failure, type):
            raise failure("provider diagnostics", request=request)
        return groq_response(url, failure)

    monkeypatch.setattr(ai_service.httpx, "post", failed)
    response = client.post("/api/ai/draft-notification", headers=login(client), json={"prompt": "Write a welcome notice"})
    assert response.status_code == status and response.json["source"] == "groq"
    assert "provider diagnostics" not in response.json["error"]
    assert client.get("/api/health").status_code == 200


def test_groq_environment_notification_assistant_and_explanation(client, app, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-from-environment")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    environment = create_app({"JWT_SECRET_KEY": app.config["JWT_SECRET_KEY"]})
    assert environment.config["GROQ_API_KEY"] == "test-key-from-environment"
    assert environment.config["GROQ_MODEL"] == "test-model"
    app.config.update(GROQ_API_KEY=environment.config["GROQ_API_KEY"], GROQ_MODEL=environment.config["GROQ_MODEL"])
    outputs = iter(['{"title":"Welcome","message":"The new intake is open."}', '{"answer":"A generic design answer."}',
                    '{"answer":"Review the failed step configuration."}'])
    monkeypatch.setattr(ai_service.httpx, "post", lambda url, **_: groq_response(url, next(outputs)))
    admin = login(client)
    response = client.post("/api/ai/draft-notification", headers=admin, json={"prompt": "Write a welcome notice"})
    assert response.status_code == 200 and response.json["title"] == "Welcome" and response.json["source"] == "groq"
    response = client.post("/api/ml/assistant", headers=admin, json={"question": "How should I name nodes?"})
    assert response.status_code == 200 and response.json["answer"] == "A generic design answer."
    from backend.services.intelligence_router import explain_failure
    with app.app_context():
        actor = db.session.scalar(db.select(User).filter_by(role="ADMIN"))
        result, status = explain_failure(actor, "Record status", "Invalid field value")
    assert status == 200 and result["source"] == "groq" and result["answer"] == "Review the failed step configuration."


def test_unconfigured_live_groq_and_invalid_graph(client):
    admin = login(client)
    assert client.post("/api/ai/generate-workflow", headers=admin, json={"prompt": "Make a process using an external API"}).status_code == 503
    graph = definitions()[2][1]
    graph["edges"].append({"id": "loop", "source": "end", "target": "start"})
    draft = client.post("/api/workflows", headers=admin, json={"definition": graph}).json["workflow"]
    result = client.post(f"/api/workflows/{draft['id']}/publish", headers=admin, json={"revision": draft["revision"]})
    assert result.status_code == 422
    assert any("cycles" in message for message in result.json["errors"])


def test_simulation_and_retry(client, monkeypatch):
    student, admin = login(client, "student"), login(client)
    graph = definitions()[2][1]
    simulated = client.post("/api/workflows/simulate", headers=admin, json={
        "definition": graph, "answers": {"item": "Cable", "cost": 10, "reason": "Lab"},
        "decisions": {"review": "APPROVED"},
    })
    assert simulated.status_code == 200 and simulated.json["application_status"] == "APPROVED"
    assert client.get("/api/executions", headers=admin).json["total"] == 3
    original = workflow_engine.HANDLERS["APPLICATION_ANALYSIS"]
    def fail(*_):
        raise workflow_engine.FlowError("Test step failure")
    monkeypatch.setitem(workflow_engine.HANDLERS, "APPLICATION_ANALYSIS", fail)
    application = intake(client, student, get_workflow(client, student))
    assert application["execution_status"] == "FAILED"
    monkeypatch.setitem(workflow_engine.HANDLERS, "APPLICATION_ANALYSIS", original)
    key = application["execution_id"]
    result = client.post(f"/api/executions/{key}/retry", headers=admin)
    assert result.status_code == 200 and result.json["execution"]["status"] == "WAITING_FOR_APPROVAL"
    assert client.post(f"/api/executions/{key}/cancel", headers=admin).json["execution"]["status"] == "CANCELLED"


def test_concurrent_approval_claim(app, client):
    student, faculty = login(client, "student"), login(client, "faculty")
    application = intake(client, student, get_workflow(client, student))
    row = get_pending(client, faculty, application["id"])
    ready = Barrier(2)
    def decide_once():
        with app.test_client() as worker:
            ready.wait(timeout=5)
            return decide(worker, faculty, row).status_code
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: decide_once(), range(2)))
    assert sorted(results) == [200, 409]
    with app.app_context():
        saved = db.session.get(Approval, row["id"])
        assert saved.decision == "APPROVED" and saved.application.execution.status == "COMPLETED"


def test_delayed_execution_and_model_fallback(app, client, monkeypatch):
    from backend.services import application_intelligence_service as intelligence
    monkeypatch.setattr(intelligence, "predict", lambda _: (None, None, None, []))
    admin, student = login(client), login(client, "student")
    graph = definitions()[2][1]
    graph["name"] = "Delayed purchase"
    graph["nodes"].append({"id": "wait", "type": "DELAY", "label": "Wait", "config": {"seconds": 1}})
    next_edge = next(edge for edge in graph["edges"] if edge["source"] == "analysis")
    next_edge["target"] = "wait"
    graph["edges"].append({"id": "waiting_done", "source": "wait", "target": "review"})
    draft = client.post("/api/workflows", headers=admin, json={"definition": graph}).json["workflow"]
    response = client.post(f"/api/workflows/{draft['id']}/publish", headers=admin, json={"revision": draft["revision"]})
    assert response.status_code == 200, response.json
    workflow = response.json["workflow"]
    application = client.post("/api/forms/submit", headers=student, json={
        "workflow_id": workflow["id"], "version_id": workflow["version_id"],
        "answers": {"item": "Cable", "cost": 10, "reason": "Lab"},
    }).json["application"]
    assert application["execution_status"] == "WAITING_FOR_DELAY"
    analysis = client.get(f"/api/intelligence/application/{application['id']}", headers=admin).json["items"][0]
    assert analysis["predicted_priority"] is None and analysis["requires_review"]
    with app.app_context():
        row = db.session.get(WorkflowExecution, application["execution_id"])
        row.resume_at = now() - timedelta(seconds=1)
        db.session.commit()
        assert workflow_engine.resume_delays() == 1
    row = client.get(f"/api/executions/{application['execution_id']}", headers=admin).json["execution"]
    assert row["status"] == "WAITING_FOR_APPROVAL"


def test_workflow_cannot_publish_automatic_approval():
    graph = definitions()[2][1]
    node = next(node for node in graph["nodes"] if node["id"] == "review")
    node.update(type="CONDITION", config={"variable": "analysis.predicted_priority", "operator": "equals", "value": "HIGH"})
    for edge in graph["edges"]:
        if edge["source"] == "review":
            edge["branch"] = "true" if edge["branch"] == "approved" else "false"
    _, errors = validate(graph)
    assert any("matching human decision" in error for error in errors)
