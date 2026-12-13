from uuid import uuid4

from fastapi.testclient import TestClient

from tulela.api.app import create_app
from tulela.core.approvals import ApprovalStore
from tulela.core.audit import AuditStore
from tulela.core.memory import MemoryStore
from tulela.core.orchestrator import AssistantOrchestrator
from tulela.core.tool_registry import ToolDefinition, ToolRegistry


class FakeProvider:
    name = "test-provider"

    async def generate(self, prompt: str, *, conversation_id: str) -> str:
        return f"Received: {prompt}"


def authenticated_client(app) -> TestClient:
    """Create an isolated authenticated client for protected API tests."""
    user = app.state.user_store.create_user(
        f"test-{uuid4().hex[:12]}", "a-long-test-password-for-auth"
    )
    session = app.state.session_store.create_session(user["id"])
    client = TestClient(app)
    client.headers.update({"Authorization": f"Bearer {session['token']}"})
    return client


def test_health_endpoint() -> None:
    response = TestClient(create_app()).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_assistant_endpoint_with_provider() -> None:
    client = authenticated_client(create_app(AssistantOrchestrator(FakeProvider())))
    response = client.post("/api/v1/assistant/message", json={"message": "Hello TULELA"})
    assert response.status_code == 200
    assert response.json()["response"] == "Received: Hello TULELA"
    assert response.json()["provider"] == "test-provider"


def test_assistant_endpoint_without_provider_returns_503() -> None:
    response = authenticated_client(create_app()).post(
        "/api/v1/assistant/message", json={"message": "Hello"}
    )
    assert response.status_code == 503


def test_capabilities_report_local_first_defaults(tmp_path) -> None:
    client = authenticated_client(
        create_app(memory_store=MemoryStore(tmp_path / "api.sqlite3"))
    )
    response = client.get("/api/v1/system/capabilities")
    assert response.status_code == 200
    assert response.json()["local_memory"] is True
    assert response.json()["external_ai_required"] is False
    assert response.json()["tool_execution_enabled"] is True


def test_memory_api_create_and_search(tmp_path) -> None:
    client = TestClient(
        create_app(memory_store=MemoryStore(tmp_path / "api.sqlite3"))
    )
    created = client.post(
        "/api/v1/memory",
        json={"content": "TULELA runs locally", "tags": ["local"]},
    )
    assert created.status_code == 200
    result = client.get("/api/v1/memory", params={"q": "locally"})
    assert result.status_code == 200
    assert result.json()[0]["id"] == created.json()["id"]


def test_tools_endpoint_lists_enabled_allowlisted_capabilities() -> None:
    response = authenticated_client(create_app()).get("/api/v1/tools")
    assert response.status_code == 200
    tools = {item["name"]: item for item in response.json()}
    assert {"memory.search", "memory.remember", "system.health"} <= tools.keys()
    assert all(item["enabled"] is True for item in tools.values())
    assert tools["memory.remember"]["requires_approval"] is True


def test_memory_search_tool_executes_without_approval(tmp_path) -> None:
    client = authenticated_client(
        create_app(
            memory_store=MemoryStore(tmp_path / "api.sqlite3"),
            audit_store=AuditStore(tmp_path / "audit.sqlite3"),
        )
    )
    client.post("/api/v1/memory", json={"content": "TULELA is local-first"})
    response = client.post(
        "/api/v1/tools/execute",
        json={"tool_name": "memory.search", "arguments": {"query": "local-first"}},
    )
    assert response.status_code == 200
    assert response.json()["result"]["items"][0]["content"] == "TULELA is local-first"


def test_memory_write_tool_requires_credentialed_one_time_approval(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TULELA_APPROVAL_KEY", "test-approval-secret")
    from tulela.config import get_settings

    get_settings.cache_clear()
    try:
        client = authenticated_client(
            create_app(
                memory_store=MemoryStore(tmp_path / "api.sqlite3"),
                audit_store=AuditStore(tmp_path / "audit.sqlite3"),
                approval_store=ApprovalStore(tmp_path / "approvals.sqlite3"),
            )
        )
        payload = {
            "tool_name": "memory.remember",
            "arguments": {"content": "Approved memory", "tags": ["test"]},
        }
        blocked = client.post("/api/v1/tools/execute", json=payload)
        assert blocked.status_code == 428
        assert client.get("/api/v1/memory").json() == []

        queued = client.post("/api/v1/tools/requests", json=payload)
        assert queued.status_code == 200
        request_id = queued.json()["id"]
        denied = client.post(
            f"/api/v1/tools/requests/{request_id}/approve",
            headers={"X-TULELA-APPROVAL-KEY": "wrong-key"},
        )
        assert denied.status_code == 401
        approved = client.post(
            f"/api/v1/tools/requests/{request_id}/approve",
            headers={"X-TULELA-APPROVAL-KEY": "test-approval-secret"},
        )
        assert approved.status_code == 200
        executed = client.post(
            "/api/v1/tools/execute",
            json={"tool_name": "memory.remember", "approval_request_id": request_id},
        )
        assert executed.status_code == 200
        assert executed.json()["result"]["content"] == "Approved memory"
        replay = client.post(
            "/api/v1/tools/execute",
            json={"tool_name": "memory.remember", "approval_request_id": request_id},
        )
        assert replay.status_code == 409
    finally:
        get_settings.cache_clear()


def test_tool_execution_rejects_unknown_tool_and_arguments() -> None:
    client = authenticated_client(create_app())
    unknown = client.post("/api/v1/tools/execute", json={"tool_name": "shell.run"})
    assert unknown.status_code == 404
    invalid = client.post(
        "/api/v1/tools/execute",
        json={"tool_name": "system.health", "arguments": {"command": "whoami"}},
    )
    assert invalid.status_code == 422


def test_registry_rejects_duplicate_and_invalid_risk() -> None:
    registry = ToolRegistry()
    definition = ToolDefinition("test.read", "Read test data.", "low", False)
    registry.register(definition)
    try:
        registry.register(definition)
    except ValueError as exc:
        assert "already registered" in str(exc)
    else:
        raise AssertionError("Duplicate tool registration should fail.")
    try:
        registry.register(ToolDefinition("test.bad", "Bad risk.", "unknown", False))
    except ValueError as exc:
        assert "risk level" in str(exc)
    else:
        raise AssertionError("Unsupported risk level should fail.")


def test_audit_records_tool_approval_request_and_execution(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TULELA_APPROVAL_KEY", "audit-test-secret")
    from tulela.config import get_settings

    get_settings.cache_clear()
    try:
        audit = AuditStore(tmp_path / "audit.sqlite3")
        client = authenticated_client(
            create_app(
                memory_store=MemoryStore(tmp_path / "memory.sqlite3"),
                audit_store=audit,
                approval_store=ApprovalStore(tmp_path / "approvals.sqlite3"),
            )
        )
        payload = {
            "tool_name": "memory.remember",
            "arguments": {"content": "do not store argument values in audit"},
        }
        queued = client.post("/api/v1/tools/requests", json=payload)
        request_id = queued.json()["id"]
        client.post(
            f"/api/v1/tools/requests/{request_id}/approve",
            headers={"X-TULELA-APPROVAL-KEY": "audit-test-secret"},
        )
        allowed = client.post(
            "/api/v1/tools/execute",
            json={"tool_name": "memory.remember", "approval_request_id": request_id},
        )
        assert allowed.status_code == 200
        events = client.get("/api/v1/audit").json()
        assert [event["status"] for event in events] == ["success", "approval_pending"]
        assert events[0]["actor"] == "local-api"
        assert events[0]["argument_names"] == ["content"]
        assert "do not store argument values" not in str(events)
    finally:
        get_settings.cache_clear()


def test_audit_survives_store_reopen_and_limits_results(tmp_path) -> None:
    path = tmp_path / "audit.sqlite3"
    first = AuditStore(path)
    first.record(
        actor="local-api",
        tool_name="system.health",
        status="success",
        argument_names=[],
        detail="ok",
    )
    reopened = AuditStore(path)
    assert reopened.list_events(1)[0]["tool_name"] == "system.health"



def test_login_me_and_logout_flow(tmp_path) -> None:
    from tulela.core.sessions import SessionStore
    from tulela.core.users import UserStore

    users = UserStore(tmp_path / "users.sqlite3")
    users.create_user("operator", "a-long-password-for-login-tests")
    sessions = SessionStore(tmp_path / "sessions.sqlite3")
    client = TestClient(
        create_app(
            user_store=users,
            session_store=sessions,
            memory_store=MemoryStore(tmp_path / "memory.sqlite3"),
            audit_store=AuditStore(tmp_path / "audit.sqlite3"),
            approval_store=ApprovalStore(tmp_path / "approvals.sqlite3"),
        )
    )

    invalid = client.post(
        "/api/v1/auth/login",
        json={"username": "operator", "password": "incorrect-password"},
    )
    assert invalid.status_code == 401
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"username": "OPERATOR", "password": "a-long-password-for-login-tests"},
    )
    assert logged_in.status_code == 200
    token = logged_in.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    current = client.get("/api/v1/auth/me", headers=headers)
    assert current.status_code == 200
    assert current.json()["username"] == "operator"

    logged_out = client.post("/api/v1/auth/logout", headers=headers)
    assert logged_out.status_code == 200
    assert logged_out.json()["logged_out"] is True
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401



def test_device_pairing_api_requires_host_login_and_explicit_approval(tmp_path) -> None:
    from tulela.core.devices import DeviceStore
    from tulela.core.sessions import SessionStore
    from tulela.core.users import UserStore

    users = UserStore(tmp_path / "users.sqlite3")
    user = users.create_user("hostuser", "a-long-password-for-device-tests")
    sessions = SessionStore(tmp_path / "sessions.sqlite3")
    devices = DeviceStore(tmp_path / "devices.sqlite3")
    client = TestClient(
        create_app(
            user_store=users,
            session_store=sessions,
            device_store=devices,
            memory_store=MemoryStore(tmp_path / "memory.sqlite3"),
            audit_store=AuditStore(tmp_path / "audit.sqlite3"),
            approval_store=ApprovalStore(tmp_path / "approvals.sqlite3"),
        )
    )

    assert client.post("/api/v1/devices/pairing-codes").status_code == 401
    session = sessions.create_session(user["id"])
    host_headers = {"Authorization": f"Bearer {session['token']}"}
    code_response = client.post("/api/v1/devices/pairing-codes", headers=host_headers)
    assert code_response.status_code == 200
    code = code_response.json()["code"]

    claim = client.post(
        "/api/v1/devices/pairing-requests",
        json={
            "code": code,
            "name": "Test Android",
            "platform": "android",
            "client_device_id": "android-test-01",
        },
    )
    assert claim.status_code == 200
    request_id = claim.json()["request_id"]
    poll_secret = claim.json()["poll_secret"]

    waiting = client.post(
        f"/api/v1/devices/pairing-requests/{request_id}/redeem",
        json={"poll_secret": poll_secret},
    )
    assert waiting.status_code == 409
    pending = client.get("/api/v1/devices", headers=host_headers)
    assert pending.status_code == 200
    assert pending.json()[0]["status"] == "pending"

    approved = client.post(
        f"/api/v1/devices/pairing-requests/{request_id}/approve",
        headers=host_headers,
    )
    assert approved.status_code == 200
    redeemed = client.post(
        f"/api/v1/devices/pairing-requests/{request_id}/redeem",
        json={"poll_secret": poll_secret},
    )
    assert redeemed.status_code == 200
    device_token = redeemed.json()["device_token"]
    device_headers = {"Authorization": f"Bearer {device_token}"}
    assert client.get("/api/v1/devices/me", headers=device_headers).status_code == 200

    device_id = redeemed.json()["device_id"]
    revoked = client.delete(f"/api/v1/devices/{device_id}", headers=host_headers)
    assert revoked.status_code == 200
    assert client.get("/api/v1/devices/me", headers=device_headers).status_code == 401


def test_sensitive_routes_require_authenticated_user_session() -> None:
    client = TestClient(create_app())
    payload = {"tool_name": "memory.remember", "arguments": {"content": "private"}}

    protected_requests = [
        ("GET", "/api/v1/system/capabilities", None),
        ("GET", "/api/v1/tools", None),
        ("POST", "/api/v1/tools/requests", payload),
        ("POST", "/api/v1/tools/execute", payload),
        ("GET", "/api/v1/audit", None),
        ("POST", "/api/v1/memory", {"content": "private"}),
        ("GET", "/api/v1/memory", None),
        ("POST", "/api/v1/assistant/message", {"message": "Hello"}),
        ("POST", "/api/v1/tools/requests/0000000000000000/approve", None),
        ("POST", "/api/v1/tools/requests/0000000000000000/reject", None),
    ]

    for method, path, body in protected_requests:
        response = client.request(method, path, json=body)
        assert response.status_code == 401, f"{method} {path} was not protected"
