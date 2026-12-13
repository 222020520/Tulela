"""Permission-gated execution for TULELA's small built-in tool allowlist."""

from typing import Any

from tulela.core.audit import AuditStore
from tulela.core.memory import MemoryStore
from tulela.core.tool_registry import ToolRegistry


class ToolNotFoundError(LookupError):
    """Raised when a requested capability is not registered."""


class ToolDisabledError(PermissionError):
    """Raised when a registered capability is disabled."""


class ApprovalRequiredError(PermissionError):
    """Raised when a tool requires explicit approval for this invocation."""


class ToolExecutor:
    """Dispatch known built-ins and persist an audit event for every attempt."""

    def __init__(
        self,
        registry: ToolRegistry,
        memory_store: MemoryStore,
        audit_store: AuditStore | None = None,
    ) -> None:
        self.registry = registry
        self.memory_store = memory_store
        self.audit_store = audit_store or AuditStore()

    def execute(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        approval_granted: bool = False,
        actor: str = "local-api",
    ) -> dict[str, Any]:
        args = arguments if arguments is not None else {}
        argument_names = list(args) if isinstance(args, dict) else []
        try:
            result = self._dispatch(name, args, approval_granted=approval_granted)
        except (
            ToolNotFoundError,
            ToolDisabledError,
            ApprovalRequiredError,
            ValueError,
            TypeError,
        ) as exc:
            status = (
                "denied"
                if isinstance(exc, (ToolDisabledError, ApprovalRequiredError, ToolNotFoundError))
                else "invalid"
            )
            self.audit_store.record(
                actor=actor,
                tool_name=name,
                status=status,
                argument_names=argument_names,
                detail=str(exc),
            )
            raise
        except Exception as exc:
            self.audit_store.record(
                actor=actor,
                tool_name=name,
                status="error",
                argument_names=argument_names,
                detail=f"{type(exc).__name__}: tool execution failed",
            )
            raise
        self.audit_store.record(
            actor=actor,
            tool_name=name,
            status="success",
            argument_names=argument_names,
            detail="Tool completed successfully.",
        )
        return result

    def _dispatch(self, name: str, args: Any, *, approval_granted: bool) -> dict[str, Any]:
        definition = self.registry.get(name)
        if definition is None:
            raise ToolNotFoundError(f"Unknown tool: {name}")
        if not definition.enabled:
            raise ToolDisabledError(f"Tool is disabled: {name}")
        if definition.requires_approval and not approval_granted:
            raise ApprovalRequiredError(f"Explicit approval is required to run: {name}")
        if not isinstance(args, dict):
            raise TypeError("Tool arguments must be an object.")

        if name == "memory.search":
            self._check_keys(args, {"query", "limit"})
            query = args.get("query")
            limit = args.get("limit", 50)
            if not isinstance(query, str) or not query.strip():
                raise ValueError("memory.search requires a non-empty query.")
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
                raise ValueError("memory.search limit must be an integer from 1 to 200.")
            return {"items": self.memory_store.search(query, limit)}

        if name == "memory.remember":
            self._check_keys(args, {"content", "tags"})
            content = args.get("content")
            tags = args.get("tags", [])
            if not isinstance(content, str):
                raise ValueError("memory.remember content must be a string.")
            if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
                raise ValueError("memory.remember tags must be a list of strings.")
            return self.memory_store.remember(content, tags)

        if name == "system.health":
            self._check_keys(args, set())
            return {"status": "ok"}

        raise ToolNotFoundError(f"No safe executor is registered for: {name}")

    @staticmethod
    def _check_keys(arguments: dict[str, Any], allowed: set[str]) -> None:
        unexpected = set(arguments) - allowed
        if unexpected:
            names = ", ".join(sorted(unexpected))
            raise ValueError(f"Unexpected tool argument(s): {names}")
