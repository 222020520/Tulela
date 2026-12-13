"""API request and response contracts."""

from typing import Any

from pydantic import BaseModel, Field


class AssistantMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)
    conversation_id: str | None = Field(default=None, max_length=128)


class AssistantMessageResponse(BaseModel):
    conversation_id: str
    message: str
    response: str
    provider: str


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=12, max_length=256)


class UserResponse(BaseModel):
    id: str
    username: str
    created_at: str
    enabled: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    user: UserResponse


class HealthResponse(BaseModel):
    status: str
    application: str
    version: str


class CapabilityResponse(BaseModel):
    local_memory: bool
    model_provider_configured: bool
    external_ai_required: bool = False
    tool_execution_enabled: bool = False


class ToolCapabilityResponse(BaseModel):
    name: str
    description: str
    risk_level: str
    requires_approval: bool
    enabled: bool


class ToolExecutionRequest(BaseModel):
    tool_name: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)
    approval_request_id: str | None = Field(default=None, min_length=16, max_length=128)


class ToolExecutionResponse(BaseModel):
    tool_name: str
    executed: bool = True
    result: dict[str, Any]


class AuditEventResponse(BaseModel):
    id: str
    created_at: str
    actor: str
    tool_name: str
    status: str
    argument_names: list[str]
    detail: str


class MemoryCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class MemoryResponse(BaseModel):
    id: str
    content: str
    tags: list[str]
    created_at: str


class ToolApprovalRequestCreate(BaseModel):
    tool_name: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolApprovalRequestResponse(BaseModel):
    id: str
    tool_name: str
    status: str
    created_at: str
    expires_at: str


class ToolApprovalDecisionResponse(BaseModel):
    id: str
    status: str


class DevicePairingCodeResponse(BaseModel):
    id: str
    code: str
    created_at: str
    expires_at: str


class DevicePairingClaimRequest(BaseModel):
    code: str = Field(min_length=8, max_length=32)
    name: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=16)
    client_device_id: str = Field(min_length=1, max_length=128)


class DevicePairingClaimResponse(BaseModel):
    request_id: str
    poll_secret: str
    status: str
    expires_at: str


class DevicePairingRedeemRequest(BaseModel):
    poll_secret: str = Field(min_length=32, max_length=128)


class DevicePairingRedeemResponse(BaseModel):
    device_id: str
    device_token: str
    name: str
    platform: str
    status: str


class DeviceApprovalResponse(BaseModel):
    request_id: str
    device_id: str
    status: str


class DeviceResponse(BaseModel):
    id: str
    name: str
    platform: str
    status: str
    created_at: str
    last_seen_at: str | None = None
    revoked_at: str | None = None


class DeviceSessionResponse(BaseModel):
    id: str
    user_id: str
    name: str
    platform: str
    status: str
