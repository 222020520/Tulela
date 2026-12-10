"""Central request orchestration with an injectable model provider."""

from uuid import uuid4

from tulela.providers.base import ModelProvider


class ModelUnavailableError(RuntimeError):
    """Raised when no language model provider has been configured."""


class AssistantOrchestrator:
    def __init__(self, provider: ModelProvider | None = None) -> None:
        self._provider = provider

    async def handle_message(
        self, message: str, conversation_id: str | None = None
    ) -> dict[str, str]:
        if self._provider is None:
            raise ModelUnavailableError(
                "No AI model provider is configured. Configure a provider before sending messages."
            )
        active_conversation_id = conversation_id or str(uuid4())
        answer = await self._provider.generate(message, conversation_id=active_conversation_id)
        return {
            "conversation_id": active_conversation_id,
            "message": message,
            "response": answer,
            "provider": self._provider.name,
        }
