"""Metadata-only registry for TULELA's explicitly allowlisted capabilities.

The registry declares which built-in tools are available. Execution is handled
separately by ToolExecutor; this catalogue never enables arbitrary code execution.
"""

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """A declared capability and its safety requirements."""

    name: str
    description: str
    risk_level: str
    requires_approval: bool
    enabled: bool = False


class ToolRegistry:
    """In-process registry of declared capabilities."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if not tool.name.strip():
            raise ValueError("Tool name cannot be empty.")
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        if tool.risk_level not in {"low", "medium", "high", "critical"}:
            raise ValueError("Unsupported tool risk level.")
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, object]]:
        return [asdict(self._tools[name]) for name in sorted(self._tools)]

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)


def build_default_registry() -> ToolRegistry:
    """Return TULELA's allowlisted built-in capabilities."""
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="memory.search",
            description="Search TULELA's local saved memories.",
            risk_level="low",
            requires_approval=False,
            enabled=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="memory.remember",
            description="Save a new item to TULELA's local memory.",
            risk_level="medium",
            requires_approval=True,
            enabled=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="system.health",
            description="Read TULELA's local service health.",
            risk_level="low",
            requires_approval=False,
            enabled=True,
        )
    )
    return registry
