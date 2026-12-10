from fastapi.testclient import TestClient
from tulela.api.app import create_app
from tulela.core.orchestrator import AssistantOrchestrator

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
    response = TestClient(create_app()).post("/api/v1/assistant/message", json={"message": "Hello"})
    assert response.status_code == 503


def test_capabilities_report_local_first_defaults(tmp_path) -> None:
    from tulela.core.memory import MemoryStore

    client = TestClient(create_app(memory_store=MemoryStore(tmp_path / "api.sqlite3")))
    response = client.get("/api/v1/system/capabilities")
    assert response.status_code == 200
    assert response.json()["local_memory"] is True
    assert response.json()["external_ai_required"] is False
    assert response.json()["tool_execution_enabled"] is False


def test_memory_api_create_and_search(tmp_path) -> None:
    from tulela.core.memory import MemoryStore

    client = TestClient(create_app(memory_store=MemoryStore(tmp_path / "api.sqlite3")))
    created = client.post(
        "/api/v1/memory",
        json={"content": "TULELA runs locally", "tags": ["local"]},
    )
    assert created.status_code == 200
    result = client.get("/api/v1/memory", params={"q": "locally"})
    assert result.status_code == 200
    assert result.json()[0]["id"] == created.json()["id"]
