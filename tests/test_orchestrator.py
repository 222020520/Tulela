from tulela.core.orchestrator import AssistantOrchestrator, ModelUnavailableError



class FakeProvider:
    name = "test-provider"

    async def generate(self, prompt: str, *, conversation_id: str) -> str:
        return f"Test response: {prompt}"


async def test_orchestrator_uses_provider_and_keeps_conversation_id() -> None:
    result = await AssistantOrchestrator(FakeProvider()).handle_message(
        "Hello", "conversation-123"
    )
    assert result["conversation_id"] == "conversation-123"
    assert result["response"] == "Test response: Hello"
    assert result["provider"] == "test-provider"


async def test_orchestrator_creates_conversation_id() -> None:
    result = await AssistantOrchestrator(FakeProvider()).handle_message("Hello")
    assert result["conversation_id"]


async def test_orchestrator_fails_clearly_without_provider() -> None:
    try:
        await AssistantOrchestrator().handle_message("Hello")
    except ModelUnavailableError as exc:
        assert "No AI model provider" in str(exc)
    else:
        raise AssertionError("Expected ModelUnavailableError")
