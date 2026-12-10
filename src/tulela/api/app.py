"""FastAPI application factory and initial TULELA endpoints."""
from fastapi import FastAPI, HTTPException, Request
from tulela import __version__
from tulela.config import get_settings
from tulela.core.orchestrator import AssistantOrchestrator, ModelUnavailableError
from tulela.schemas import AssistantMessageRequest, AssistantMessageResponse, HealthResponse

def create_app(orchestrator: AssistantOrchestrator | None = None) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="The modular core API for the TULELA personal AI operating system.",
    )
    app.state.orchestrator = orchestrator or AssistantOrchestrator()

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", application=settings.app_name, version=__version__)

    @app.post(f"{settings.api_prefix}/assistant/message", response_model=AssistantMessageResponse, tags=["assistant"])
    async def send_message(payload: AssistantMessageRequest, request: Request) -> AssistantMessageResponse:
        try:
            result = await request.app.state.orchestrator.handle_message(
                payload.message, payload.conversation_id
            )
        except ModelUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return AssistantMessageResponse(**result)

    return app

app = create_app()
