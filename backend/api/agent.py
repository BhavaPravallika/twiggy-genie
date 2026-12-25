"""Authenticated Genie AI Agent chat (SSE) and health endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.auth import get_current_user
from backend.models import User
from backend.schemas import AgentChatRequest, AgentHealthResponse
from backend.services.agent_service import (
    get_configured_model_name,
    get_mcp_endpoint_url,
    is_gemini_configured,
    stream_genie_chat,
)

router = APIRouter(prefix="/api/agent", tags=["agent"])
_bearer_scheme = HTTPBearer(auto_error=False)


@router.get("/health", response_model=AgentHealthResponse)
def agent_health(
    _current_user: User = Depends(get_current_user),
) -> AgentHealthResponse:
    """Report Genie agent readiness without exposing API keys or credentials."""
    configured = is_gemini_configured()
    return AgentHealthResponse(
        status="ok" if configured else "degraded",
        gemini_configured=configured,
        model=get_configured_model_name(),
        mcp_endpoint=get_mcp_endpoint_url(),
    )


@router.post("/chat")
async def agent_chat(
    payload: AgentChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> StreamingResponse:
    """Stream Genie assistant responses and live MCP tool activity over SSE."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return StreamingResponse(
        stream_genie_chat(
            user=current_user,
            bearer_token=credentials.credentials,
            messages=payload.messages,
            asgi_app=request.app,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
