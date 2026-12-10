"""FastAPI application factory and local-first TULELA endpoints."""
from fastapi import FastAPI, HTTPException, Query, Request

from tulela import __version__
from tulela.config import get_settings
from tulela.core.memory import MemoryStore
from tulela.core.orchestrator import AssistantOrchestrator, ModelUnavailableError
from tulela.core.tool_registry import build_default_registry
from tulela.schemas import (
    AssistantMessageRequest,
    AssistantMessageResponse,
    CapabilityResponse,
    HealthResponse,
    MemoryCreateRequest,
    MemoryResponse,
    ToolCapabilityResponse,
)


def create_app(
    orchestrator: AssistantOrchestrator | None = None,
    memory_store: MemoryStore | None = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="The modular, local-first core API for the TULELA personal AI operating system.",
    )
    app.state.orchestrator = orchestrator or AssistantOrchestrator()
    app.state.memory_store = memory_store or MemoryStore(settings.memory_db_path)
    app.state.tool_registry = build_default_registry()

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", application=settings.app_name, version=__version__)

    @app.get(
        f"{settings.api_prefix}/system/capabilities",
        response_model=CapabilityResponse,
        tags=["system"],
    )
    async def capabilities(request: Request) -> CapabilityResponse:
        return CapabilityResponse(
            local_memory=True,
            model_provider_configured=request.app.state.orchestrator._provider is not None,
        )

    @app.get(
        f"{settings.api_prefix}/tools",
        response_model=list[ToolCapabilityResponse],
        tags=["tools"],
    )
    async def list_tools(request: Request) -> list[ToolCapabilityResponse]:
        """List declared capabilities; this endpoint never executes a tool."""
        return [
            ToolCapabilityResponse(**item)
            for item in request.app.state.tool_registry.list_tools()
        ]

    @app.post(f"{settings.api_prefix}/memory", response_model=MemoryResponse, tags=["memory"])
    async def create_memory(payload: MemoryCreateRequest, request: Request) -> MemoryResponse:
        try:
            item = request.app.state.memory_store.remember(payload.content, payload.tags)
            return MemoryResponse(**item)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get(f"{settings.api_prefix}/memory", response_model=list[MemoryResponse], tags=["memory"])
    async def list_memories(
        request: Request,
        q: str | None = Query(default=None, max_length=500),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> list[MemoryResponse]:
        store = request.app.state.memory_store
        items = store.search(q, limit) if q else store.list_memories(limit)
        return [MemoryResponse(**item) for item in items]

    @app.post(
        f"{settings.api_prefix}/assistant/message",
        response_model=AssistantMessageResponse,
        tags=["assistant"],
    )
    async def send_message(
        payload: AssistantMessageRequest, request: Request
    ) -> AssistantMessageResponse:
        try:
            result = await request.app.state.orchestrator.handle_message(
                payload.message, payload.conversation_id
            )
        except ModelUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return AssistantMessageResponse(**result)

    return app


app = create_app()
