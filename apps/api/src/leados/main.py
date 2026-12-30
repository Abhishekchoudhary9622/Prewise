"""FastAPI application factory for Prewise LeadOS."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from leados import __version__
from leados.api.deps import AppContainer
from leados.api.errors import register_exception_handlers
from leados.api.v1 import crm, ingestion, ops
from leados.config import Settings, get_settings
from leados.db.store import InMemoryLeadOSStore, LeadOSStore
from leados.followup.channels import ChannelAdapter, MockChannelAdapter
from leados.followup.worker import OutboxWorker
from leados.llm.base import LLMProvider
from leados.llm.factory import build_llm_provider
from leados.meetings.service import MeetingService
from leados.observability.logging import configure_logging, get_logger, set_correlation_id
from leados.orchestration.runner import LeadWorkflowService
from leados.review.service import ReviewService

logger = get_logger("leados.app")


def build_container(
    settings: Settings,
    *,
    store_override: LeadOSStore | None = None,
    llm_override: tuple[LLMProvider, str] | None = None,
    channel_override: ChannelAdapter | None = None,
) -> AppContainer:
    if store_override is not None:
        store = store_override
    elif settings.effective_storage_backend == "postgres":
        from leados.db.postgres_store import PostgresLeadOSStore

        store = PostgresLeadOSStore(settings.database_url)
    else:
        store = InMemoryLeadOSStore()

    llm_provider, model_name = llm_override or build_llm_provider(settings)
    channel_adapter = channel_override or MockChannelAdapter()
    outbox_worker = OutboxWorker(
        store=store,
        channel_adapter=channel_adapter,
        stale_lock_seconds=settings.outbox_stale_lock_seconds,
    )
    workflow_service = LeadWorkflowService(
        store=store,
        llm_provider=llm_provider,
        model_name=model_name,
        settings=settings,
        outbox_worker=outbox_worker,
    )
    return AppContainer(
        settings=settings,
        store=store,
        channel_adapter=channel_adapter,
        outbox_worker=outbox_worker,
        workflow_service=workflow_service,
        review_service=ReviewService(store=store),
        meeting_service=MeetingService(store=store),
        model_provider=llm_provider.provider_name,
        model_name=model_name,
    )


def create_app(
    settings: Settings | None = None,
    *,
    container_override: AppContainer | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        if container_override is not None:
            app.state.container = container_override
        else:
            app.state.container = build_container(cfg)
        c: AppContainer = app.state.container
        if cfg.seed_demo_data and cfg.app_env in ("local", "test"):
            from leados.seed import seed_demo_data

            seed_res = await seed_demo_data(
                store=c.store,
                workflow_service=c.workflow_service,
                eval_report_path=cfg.eval_report_path,
            )
            logger.info("demo_data_seeded", **seed_res)
        logger.info(
            "leados_started",
            version=__version__,
            env=cfg.app_env,
            storage=c.store.backend_name,
            llm_provider=c.model_provider,
            model=c.model_name,
        )
        yield
        logger.info("leados_shutdown")

    app = FastAPI(
        title="Prewise LeadOS API",
        version=__version__,
        description="Agentic AI Lead Automation Platform — deterministic control plane over LangGraph orchestration.",
        lifespan=lifespan,
    )
    if container_override is not None:
        app.state.container = container_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def correlation_middleware(request: Request, call_next: Any) -> Any:
        cid = request.headers.get("X-Correlation-ID") or f"req-{uuid.uuid4().hex[:12]}"
        set_correlation_id(cid)
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        return response

    register_exception_handlers(app)

    app.include_router(ingestion.router, prefix="/api/v1")
    app.include_router(crm.router, prefix="/api/v1")
    app.include_router(ops.router, prefix="/api/v1")

    return app


app = create_app()
