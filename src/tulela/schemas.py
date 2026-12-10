"""API request and response contracts."""
from pydantic import BaseModel, Field

class AssistantMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)
    conversation_id: str | None = Field(default=None, max_length=128)

class AssistantMessageResponse(BaseModel):
    conversation_id: str
    message: str
    response: str
    provider: str

class HealthResponse(BaseModel):
    status: str
    application: str
    version: str
