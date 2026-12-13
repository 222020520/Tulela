"""FastAPI application factory and local-first TULELA endpoints."""

from hmac import compare_digest

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from tulela import __version__
from tulela.config import get_settings
from tulela.core.approvals import ApprovalRequestError, ApprovalStore
from tulela.core.audit import AuditStore
from tulela.core.devices import DevicePairingError, DeviceStore
from tulela.core.memory import MemoryStore
from tulela.core.orchestrator import AssistantOrchestrator, ModelUnavailableError
from tulela.core.sessions import SessionStore
from tulela.core.tool_executor import (
    ApprovalRequiredError,
    ToolDisabledError,
    ToolExecutor,
    ToolNotFoundError,
)
from tulela.core.tool_registry import build_default_registry
from tulela.core.users import UserStore
from tulela.schemas import (
    AssistantMessageRequest,
    AssistantMessageResponse,
    AuditEventResponse,
    CapabilityResponse,
    DeviceApprovalResponse,
    DevicePairingClaimRequest,
    DevicePairingClaimResponse,
    DevicePairingCodeResponse,
    DevicePairingRedeemRequest,
    DevicePairingRedeemResponse,
    DeviceResponse,
    DeviceSessionResponse,
    HealthResponse,
    LoginRequest,
    LoginResponse,
    MemoryCreateRequest,
    MemoryResponse,
    ToolApprovalDecisionResponse,
    ToolApprovalRequestCreate,
    ToolApprovalRequestResponse,
    ToolCapabilityResponse,
    ToolExecutionRequest,
    ToolExecutionResponse,
    UserResponse,
)
from tulela.transport import is_loopback_address, remote_request_is_allowed


def create_app(
    orchestrator: AssistantOrchestrator | None = None,
    memory_store: MemoryStore | None = None,
    audit_store: AuditStore | None = None,
    approval_store: ApprovalStore | None = None,
    user_store: UserStore | None = None,
    session_store: SessionStore | None = None,
    device_store: DeviceStore | None = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="The modular, local-first core API for the TULELA personal AI operating system.",
    )
    app.state.orchestrator = orchestrator or AssistantOrchestrator()
    app.state.memory_store = memory_store or MemoryStore(settings.memory_db_path)
    app.state.audit_store = audit_store or AuditStore(settings.audit_db_path)
    app.state.approval_store = approval_store or ApprovalStore(settings.approval_db_path)
    app.state.user_store = user_store or UserStore(settings.user_db_path)
    app.state.session_store = session_store or SessionStore(settings.session_db_path)
    app.state.device_store = device_store or DeviceStore(settings.device_db_path)
    app.state.tool_registry = build_default_registry()

    @app.middleware("http")
    async def restrict_remote_clients(request: Request, call_next):
        """Keep unauthenticated host APIs inaccessible from LAN devices."""
        client_host = request.client.host if request.client else ""
        if (
            not is_loopback_address(settings.host)
            and not is_loopback_address(client_host)
            and not remote_request_is_allowed(request.method, request.url.path, settings.api_prefix)
        ):
            return JSONResponse(
                status_code=403,
                content={"detail": "This endpoint is not enabled for remote devices."},
            )
        return await call_next(request)

    app.state.tool_executor = ToolExecutor(
        app.state.tool_registry, app.state.memory_store, app.state.audit_store
    )

    @app.post(
        f"{settings.api_prefix}/auth/login",
        response_model=LoginResponse,
        tags=["authentication"],
    )
    async def login(payload: LoginRequest, request: Request) -> LoginResponse:
        """Verify local credentials and issue an opaque bearer session."""
        user = request.app.state.user_store.authenticate(payload.username, payload.password)
        if user is None:
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        session = request.app.state.session_store.create_session(
            user["id"], ttl_seconds=settings.session_ttl_seconds
        )
        return LoginResponse(
            access_token=session["token"],
            expires_at=session["expires_at"],
            user=UserResponse(**user),
        )

    def require_session(request: Request, authorization: str | None) -> tuple[dict, dict]:
        if authorization is None:
            raise HTTPException(status_code=401, detail="A bearer session is required.")
        scheme, separator, token = authorization.partition(" ")
        if not separator or scheme.lower() != "bearer" or not token:
            raise HTTPException(status_code=401, detail="A valid bearer session is required.")
        session = request.app.state.session_store.get_session(token)
        if session is None:
            raise HTTPException(status_code=401, detail="Session is invalid, expired, or revoked.")
        user = request.app.state.user_store.get_user_by_id(session["user_id"])
        if user is None or not user["enabled"]:
            raise HTTPException(status_code=401, detail="Session account is unavailable.")
        return session, user

    def authenticated_user(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict:
        """Require a valid, enabled local user session for protected API routes."""
        _, user = require_session(request, authorization)
        return user

    @app.get(
        f"{settings.api_prefix}/auth/me",
        response_model=UserResponse,
        tags=["authentication"],
    )
    async def current_user(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> UserResponse:
        """Return the account associated with the supplied bearer session."""
        _, user = require_session(request, authorization)
        return UserResponse(**user)

    @app.post(f"{settings.api_prefix}/auth/logout", tags=["authentication"])
    async def logout(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, bool]:
        """Revoke the current bearer session."""
        require_session(request, authorization)
        token = authorization.partition(" ")[2] if authorization else ""
        request.app.state.session_store.revoke_session(token)
        return {"logged_out": True}


    @app.post(
        f"{settings.api_prefix}/devices/pairing-codes",
        response_model=DevicePairingCodeResponse,
        tags=["devices"],
    )
    async def create_device_pairing_code(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> DevicePairingCodeResponse:
        """Create a short-lived code from an authenticated Windows host session."""
        _, user = require_session(request, authorization)
        item = request.app.state.device_store.create_pairing_code(user["id"])
        return DevicePairingCodeResponse(**item)

    @app.post(
        f"{settings.api_prefix}/devices/pairing-requests",
        response_model=DevicePairingClaimResponse,
        tags=["devices"],
    )
    async def claim_device_pairing(
        payload: DevicePairingClaimRequest, request: Request
    ) -> DevicePairingClaimResponse:
        """Claim a one-use pairing code from the mobile client."""
        try:
            item = request.app.state.device_store.claim_pairing(
                payload.code,
                name=payload.name,
                platform=payload.platform,
                client_device_id=payload.client_device_id,
            )
        except DevicePairingError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return DevicePairingClaimResponse(**item)

    @app.post(
        f"{settings.api_prefix}/devices/pairing-requests/{{request_id}}/approve",
        response_model=DeviceApprovalResponse,
        tags=["devices"],
    )
    async def approve_device_pairing(
        request_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> DeviceApprovalResponse:
        """Require an authenticated host user to approve the pending device."""
        _, user = require_session(request, authorization)
        try:
            item = request.app.state.device_store.approve_pairing(user["id"], request_id)
        except DevicePairingError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return DeviceApprovalResponse(**item)

    @app.post(
        f"{settings.api_prefix}/devices/pairing-requests/{{request_id}}/redeem",
        response_model=DevicePairingRedeemResponse,
        tags=["devices"],
    )
    async def redeem_device_pairing(
        request_id: str,
        payload: DevicePairingRedeemRequest,
        request: Request,
    ) -> DevicePairingRedeemResponse:
        """Issue the device bearer token once, after host approval."""
        try:
            item = request.app.state.device_store.redeem_pairing(
                request_id, payload.poll_secret
            )
        except DevicePairingError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return DevicePairingRedeemResponse(**item)

    @app.get(
        f"{settings.api_prefix}/devices",
        response_model=list[DeviceResponse],
        tags=["devices"],
    )
    async def list_paired_devices(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> list[DeviceResponse]:
        """List pending, active and revoked devices for the signed-in host user."""
        _, user = require_session(request, authorization)
        return [
            DeviceResponse(**item)
            for item in request.app.state.device_store.list_devices(user["id"])
        ]

    @app.delete(f"{settings.api_prefix}/devices/{{device_id}}", tags=["devices"])
    async def revoke_paired_device(
        device_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, bool]:
        """Revoke a device owned by the signed-in host user."""
        _, user = require_session(request, authorization)
        revoked = request.app.state.device_store.revoke_device(user["id"], device_id)
        if not revoked:
            raise HTTPException(status_code=404, detail="Active or pending device not found.")
        return {"revoked": True}

    @app.get(
        f"{settings.api_prefix}/devices/me",
        response_model=DeviceSessionResponse,
        tags=["devices"],
    )
    async def current_device(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> DeviceSessionResponse:
        """Validate an Android or companion-device bearer credential."""
        if authorization is None:
            raise HTTPException(status_code=401, detail="A device bearer token is required.")
        scheme, separator, token = authorization.partition(" ")
        if not separator or scheme.lower() != "bearer" or not token:
            raise HTTPException(status_code=401, detail="A valid device bearer token is required.")
        device = request.app.state.device_store.authenticate_device(token)
        if device is None:
            raise HTTPException(status_code=401, detail="Device credential is invalid or revoked.")
        return DeviceSessionResponse(**device)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", application=settings.app_name, version=__version__)

    @app.get(
        f"{settings.api_prefix}/system/capabilities",
        response_model=CapabilityResponse,
        tags=["system"],
    )
    async def capabilities(
        request: Request, _user: dict = Depends(authenticated_user)
    ) -> CapabilityResponse:
        return CapabilityResponse(
            local_memory=True,
            model_provider_configured=request.app.state.orchestrator._provider is not None,
            tool_execution_enabled=True,
        )

    @app.get(
        f"{settings.api_prefix}/tools",
        response_model=list[ToolCapabilityResponse],
        tags=["tools"],
    )
    async def list_tools(
        request: Request, _user: dict = Depends(authenticated_user)
    ) -> list[ToolCapabilityResponse]:
        """List explicitly allowlisted capabilities."""
        return [
            ToolCapabilityResponse(**item)
            for item in request.app.state.tool_registry.list_tools()
        ]

    @app.post(
        f"{settings.api_prefix}/tools/requests",
        response_model=ToolApprovalRequestResponse,
        tags=["tools"],
    )
    async def create_tool_approval(
        payload: ToolApprovalRequestCreate,
        request: Request,
        _user: dict = Depends(authenticated_user),
    ) -> ToolApprovalRequestResponse:
        """Queue a sensitive tool call for an explicit local approval decision."""
        definition = request.app.state.tool_registry.get(payload.tool_name)
        if definition is None:
            raise HTTPException(status_code=404, detail="Unknown tool.")
        if not definition.enabled:
            raise HTTPException(status_code=403, detail="Tool is disabled.")
        if not definition.requires_approval:
            raise HTTPException(
                status_code=422, detail="This tool does not require an approval request."
            )
        item = request.app.state.approval_store.create(
            payload.tool_name, payload.arguments
        )
        request.app.state.audit_store.record(
            actor="local-api",
            tool_name=payload.tool_name,
            status="approval_pending",
            argument_names=list(payload.arguments),
            detail="Sensitive tool call queued for approval.",
        )
        return ToolApprovalRequestResponse(**item)

    def verify_approval_key(supplied_key: str | None) -> None:
        configured_key = settings.approval_key
        if not configured_key:
            raise HTTPException(
                status_code=503,
                detail="Approvals are disabled. Configure TULELA_APPROVAL_KEY first.",
            )
        if supplied_key is None or not compare_digest(supplied_key, configured_key):
            raise HTTPException(status_code=401, detail="Invalid approval credential.")

    @app.post(
        f"{settings.api_prefix}/tools/requests/{{request_id}}/approve",
        response_model=ToolApprovalDecisionResponse,
        tags=["tools"],
    )
    async def approve_tool_request(
        request_id: str,
        request: Request,
        approval_key: str | None = Header(default=None, alias="X-TULELA-APPROVAL-KEY"),
        _user: dict = Depends(authenticated_user),
    ) -> ToolApprovalDecisionResponse:
        """Approve a pending tool call using the separately configured local key."""
        verify_approval_key(approval_key)
        try:
            result = request.app.state.approval_store.decide(request_id, approved=True)
        except ApprovalRequestError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return ToolApprovalDecisionResponse(**result)

    @app.post(
        f"{settings.api_prefix}/tools/requests/{{request_id}}/reject",
        response_model=ToolApprovalDecisionResponse,
        tags=["tools"],
    )
    async def reject_tool_request(
        request_id: str,
        request: Request,
        approval_key: str | None = Header(default=None, alias="X-TULELA-APPROVAL-KEY"),
        _user: dict = Depends(authenticated_user),
    ) -> ToolApprovalDecisionResponse:
        """Reject a pending tool call using the separately configured local key."""
        verify_approval_key(approval_key)
        try:
            result = request.app.state.approval_store.decide(request_id, approved=False)
        except ApprovalRequestError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return ToolApprovalDecisionResponse(**result)

    @app.post(
        f"{settings.api_prefix}/tools/execute",
        response_model=ToolExecutionResponse,
        tags=["tools"],
    )
    async def execute_tool(
        payload: ToolExecutionRequest,
        request: Request,
        _user: dict = Depends(authenticated_user),
    ) -> ToolExecutionResponse:
        """Execute allowlisted tools; sensitive tools need a consumed approval request."""
        definition = request.app.state.tool_registry.get(payload.tool_name)
        if definition is None:
            raise HTTPException(status_code=404, detail=f"Unknown tool: {payload.tool_name}")
        arguments = payload.arguments
        approval_granted = False
        if definition.requires_approval:
            if not payload.approval_request_id:
                raise HTTPException(
                    status_code=428,
                    detail="Create and approve a tool request before execution.",
                )
            try:
                arguments = request.app.state.approval_store.consume(
                    payload.approval_request_id, payload.tool_name
                )
            except ApprovalRequestError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            approval_granted = True
        try:
            result = request.app.state.tool_executor.execute(
                payload.tool_name, arguments, approval_granted=approval_granted
            )
        except ToolNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ToolDisabledError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ApprovalRequiredError as exc:
            raise HTTPException(status_code=428, detail=str(exc)) from exc
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return ToolExecutionResponse(tool_name=payload.tool_name, result=result)

    @app.get(
        f"{settings.api_prefix}/audit",
        response_model=list[AuditEventResponse],
        tags=["audit"],
    )
    async def list_audit_events(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        _user: dict = Depends(authenticated_user),
    ) -> list[AuditEventResponse]:
        """Return recent tool activity without exposing argument values."""
        events = request.app.state.audit_store.list_events(limit)
        return [AuditEventResponse(**event) for event in events]

    @app.post(f"{settings.api_prefix}/memory", response_model=MemoryResponse, tags=["memory"])
    async def create_memory(
        payload: MemoryCreateRequest,
        request: Request,
        _user: dict = Depends(authenticated_user),
    ) -> MemoryResponse:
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
        _user: dict = Depends(authenticated_user),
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
        payload: AssistantMessageRequest,
        request: Request,
        _user: dict = Depends(authenticated_user),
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
