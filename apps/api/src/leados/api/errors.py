"""RFC 9457 Problem Details error handling (incl. safe DB/system failure mapping)."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from leados.db.store import DuplicateKeyError, OptimisticLockError
from leados.meetings.service import MeetingPolicyError
from leados.observability.logging import get_correlation_id, get_logger
from leados.review.service import ReviewPolicyError

logger = get_logger("leados.api.errors")

try:
    import psycopg2  # type: ignore[import-untyped]
    DB_EXC_TYPES: tuple[type[BaseException], ...] = (psycopg2.Error, ConnectionError, TimeoutError)
except ImportError:
    DB_EXC_TYPES = (ConnectionError, TimeoutError)


def problem_response(
    *,
    status: int,
    title: str,
    detail: str,
    instance: str,
    type_uri: str = "about:blank",
    errors: list[dict[str, object]] | None = None,
) -> JSONResponse:
    body: dict[str, object] = {
        "type": type_uri,
        "title": title,
        "status": status,
        "detail": detail,
        "instance": instance,
        "correlation_id": get_correlation_id(),
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(status_code=status, content=body, media_type="application/problem+json")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation_err(request: Request, exc: RequestValidationError) -> JSONResponse:
        return problem_response(
            status=422,
            title="Validation Error",
            detail="Request payload failed schema validation.",
            instance=str(request.url.path),
            type_uri="https://leados.prewise.dev/problems/validation-error",
            errors=[{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()],
        )

    @app.exception_handler(LookupError)
    async def _not_found(request: Request, exc: LookupError) -> JSONResponse:
        return problem_response(status=404, title="Not Found", detail=str(exc), instance=str(request.url.path))

    @app.exception_handler(DuplicateKeyError)
    async def _conflict(request: Request, exc: DuplicateKeyError) -> JSONResponse:
        return problem_response(status=409, title="Conflict", detail=str(exc), instance=str(request.url.path))

    @app.exception_handler(OptimisticLockError)
    async def _opt_lock(request: Request, exc: OptimisticLockError) -> JSONResponse:
        return problem_response(status=409, title="Concurrent Modification", detail=str(exc), instance=str(request.url.path))

    @app.exception_handler(MeetingPolicyError)
    async def _meet_policy(request: Request, exc: MeetingPolicyError) -> JSONResponse:
        return problem_response(status=403, title="Policy Violation", detail=str(exc), instance=str(request.url.path))

    @app.exception_handler(ReviewPolicyError)
    async def _rev_policy(request: Request, exc: ReviewPolicyError) -> JSONResponse:
        return problem_response(status=400, title="Review Action Rejected", detail=str(exc), instance=str(request.url.path))

    @app.exception_handler(HTTPException)
    async def _http_exc(request: Request, exc: HTTPException) -> JSONResponse:
        return problem_response(status=exc.status_code, title="Request Error", detail=str(exc.detail), instance=str(request.url.path))

    @app.exception_handler(Exception)
    async def _unexpected_exc(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_api_error", path=str(request.url.path), error_type=type(exc).__name__, error=str(exc)[:300])
        if isinstance(exc, DB_EXC_TYPES):
            return problem_response(
                status=503,
                title="Service Temporarily Unavailable",
                detail="Database or upstream dependency is temporarily unavailable. Please retry.",
                instance=str(request.url.path),
                type_uri="https://leados.prewise.dev/problems/dependency-unavailable",
            )
        return problem_response(
            status=500,
            title="Internal Server Error",
            detail="An unexpected error occurred. Reference correlation_id when contacting support.",
            instance=str(request.url.path),
            type_uri="https://leados.prewise.dev/problems/internal-error",
        )
