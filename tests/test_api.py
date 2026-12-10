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
