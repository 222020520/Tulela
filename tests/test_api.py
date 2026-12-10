from fastapi.testclient import TestClient

from tulela.api.app import create_app
from tulela.core.audit import AuditStore
from tulela.core.memory import MemoryStore
from tulela.core.orchestrator import AssistantOrchestrator
from tulela.core.tool_registry import ToolDefinition, ToolRegistry


class FakeProvider:
    name = "test-provider"

    async def generate(self, prompt: str, *, conversation_id: str) -> str:
        return f"Received: {prompt}"


def test_health_endpoint() -> None:
    response = TestClient(create_app()).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_assistant_endpoint_with_provider() -> None:
    client = TestClient(create_app(AssistantOrchestrator(FakeProvider())))
    response = client.post("/api/v1/assistant/message", json={"message": "Hello TULELA"})
    assert response.status_code == 200
    assert response.json()["response"] == "Received: Hello TULELA"
    assert response.json()["provider"] == "test-provider"


def test_assistant_endpoint_without_provider_returns_503() -> None:
    response = TestClient(create_app()).post(
        "/api/v1/assistant/message", json={"message": "Hello"}
    )
    assert response.status_code == 503


def test_capabilities_report_local_first_defaults(tmp_path) -> None:
    client = TestClient(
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
    response = TestClient(create_app()).get("/api/v1/tools")
    assert response.status_code == 200
    tools = {item["name"]: item for item in response.json()}
    assert {"memory.search", "memory.remember", "system.health"} <= tools.keys()
    assert all(item["enabled"] is True for item in tools.values())
    assert tools["memory.remember"]["requires_approval"] is True


def test_memory_search_tool_executes_without_approval(tmp_path) -> None:
    client = TestClient(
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


def test_memory_write_tool_requires_per_call_approval(tmp_path) -> None:
    client = TestClient(
        create_app(
            memory_store=MemoryStore(tmp_path / "api.sqlite3"),
            audit_store=AuditStore(tmp_path / "audit.sqlite3"),
        )
    )
    payload = {
        "tool_name": "memory.remember",
        "arguments": {"content": "Approved memory", "tags": ["test"]},
    }
    blocked = client.post("/api/v1/tools/execute", json=payload)
    assert blocked.status_code == 428
    assert client.get("/api/v1/memory").json() == []

    approved = client.post(
        "/api/v1/tools/execute",
        json={**payload, "approved": True},
    )
    assert approved.status_code == 200
    assert approved.json()["result"]["content"] == "Approved memory"


def test_tool_execution_rejects_unknown_tool_and_arguments() -> None:
    client = TestClient(create_app())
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


def test_audit_records_success_and_approval_denial(tmp_path) -> None:
    audit = AuditStore(tmp_path / "audit.sqlite3")
    app = create_app(
        memory_store=MemoryStore(tmp_path / "memory.sqlite3"),
        audit_store=audit,
    )
    client = TestClient(app)
    payload = {
        "tool_name": "memory.remember",
        "arguments": {"content": "do not store argument values in audit"},
    }
    denied = client.post("/api/v1/tools/execute", json=payload)
    assert denied.status_code == 428
    allowed = client.post(
        "/api/v1/tools/execute", json={**payload, "approved": True}
    )
    assert allowed.status_code == 200
    events = client.get("/api/v1/audit").json()
    assert [event["status"] for event in events] == ["success", "denied"]
    assert events[0]["actor"] == "local-api"
    assert events[0]["argument_names"] == ["content"]
    assert "do not store argument values" not in str(events)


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
