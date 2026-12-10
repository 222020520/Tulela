"""Provider-neutral interface for language model integrations."""

from typing import Protocol


class ModelProvider(Protocol):
    @property
    def name(self) -> str:
        """Stable provider identifier for logs and API responses."""

    async def generate(self, prompt: str, *, conversation_id: str) -> str:
        """Generate a response for a user prompt."""
