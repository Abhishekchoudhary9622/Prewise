"""FastAPI dependencies, application container, and JWT/RBAC auth guards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import jwt
from fastapi import Depends, Header, HTTPException, Request

from leados.config import Settings
from leados.db.store import LeadOSStore
from leados.followup.channels import ChannelAdapter
from leados.followup.worker import OutboxWorker
from leados.meetings.service import MeetingService
from leados.orchestration.runner import LeadWorkflowService
from leados.review.service import ReviewService

Role = Literal["admin", "reviewer", "viewer"]
ROLE_RANK: dict[str, int] = {"viewer": 1, "reviewer": 2, "admin": 3}


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: Role
    email: str | None = None


@dataclass
class AppContainer:
    settings: Settings
    store: LeadOSStore
    channel_adapter: ChannelAdapter
    outbox_worker: OutboxWorker
    workflow_service: LeadWorkflowService
    review_service: ReviewService
    meeting_service: MeetingService
    model_provider: str
    model_name: str


def get_container(request: Request) -> AppContainer:
    return request.app.state.container  # type: ignore[no-any-return]


def get_current_principal(
    request: Request,
    authorization: str | None = Header(default=None),
) -> Principal:
    container = get_container(request)
    settings = container.settings

    if settings.demo_auth_bypass and settings.app_env in ("local", "test"):
        return Principal(user_id="local-demo-operator", role=settings.demo_user_role, email="operator@local.dev")

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer authentication token.")

    token = authorization.split(" ", 1)[1].strip()
    if not settings.supabase_jwt_secret:
        raise HTTPException(status_code=401, detail="JWT verification is not configured on this server.")

    try:
        claims = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid JWT token: {exc}") from exc

    role_raw = (claims.get("app_metadata") or {}).get("role") or claims.get("role") or "viewer"
    role: Role = role_raw if role_raw in ROLE_RANK else "viewer"  # type: ignore[assignment]
    return Principal(user_id=str(claims.get("sub") or "unknown"), role=role, email=claims.get("email"))


def require_role(min_role: Role):
    def _dep(principal: Principal = Depends(get_current_principal)) -> Principal:
        if ROLE_RANK.get(principal.role, 0) < ROLE_RANK[min_role]:
            raise HTTPException(status_code=403, detail=f"Requires role '{min_role}' or higher.")
        return principal

    return _dep
