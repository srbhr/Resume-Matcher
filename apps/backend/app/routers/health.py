"""Health check and status endpoints."""

import logging

from fastapi import APIRouter

from app.chatgpt_auth import is_connected as chatgpt_is_connected
from app.config import settings
from app.database import db
from app.llm import (
    AGENT_PROVIDER,
    LLMConfig,
    check_llm_health,
    get_llm_config,
    operation_timeout_seconds,
)
from app.schemas import HealthResponse, StatusResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

# Returned for database_stats when the stats query itself fails, so /status can
# still respond (degraded) instead of 500-ing. "available": False tells clients
# the zeros are placeholders, not an empty database.
_EMPTY_DB_STATS = {
    "total_resumes": 0,
    "total_jobs": 0,
    "total_improvements": 0,
    "has_master_resume": False,
    "available": False,
}


def _request_timeout_seconds(config: LLMConfig | None) -> float:
    """The AI operation budget the web app should wait for, isolated like the rest.

    ``config`` is the one ``get_status`` already loaded; None when that failed,
    and the lookup is then made (and may fail) here.
    """
    try:
        return operation_timeout_seconds(config)
    except Exception:
        logger.exception("Status: request timeout lookup failed")
        return float(settings.request_timeout_seconds)


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Lightweight liveness check for Docker HEALTHCHECK.

    Does NOT call the LLM provider. Use GET /status for full LLM health.
    """
    return HealthResponse(status="healthy")


@router.get("/status", response_model=StatusResponse)
async def get_status() -> StatusResponse:
    """Get comprehensive application status.

    Each subsystem check is isolated: a failure in the LLM health probe or the
    database stats query degrades only its own field instead of 500-ing the
    whole endpoint, so the status page can still report partial/degraded state.
    """
    llm_configured = False
    llm_healthy = False
    agent_mode = False
    config: LLMConfig | None = None
    try:
        config = get_llm_config()
        # In agent mode the user's coding agent does the AI work, so the app
        # has no model of its own to configure.
        agent_mode = config.provider == AGENT_PROVIDER
        # ollama / openai_compatible / claude_cli run without a key, matching
        # check_llm_health. chatgpt is configured once the user has signed in.
        llm_configured = not agent_mode and (
            bool(config.api_key)
            or config.provider in ("ollama", "openai_compatible", "claude_cli")
            or (config.provider == "chatgpt" and chatgpt_is_connected())
        )
        llm_status = await check_llm_health(config)
        llm_healthy = bool(llm_status.get("healthy"))
    except Exception:
        logger.exception("Status: LLM health check failed")

    db_stats: dict = dict(_EMPTY_DB_STATS)
    try:
        db_stats = await db.get_stats()
    except Exception:
        logger.exception("Status: database stats failed")

    has_master_resume = bool(db_stats.get("has_master_resume"))

    return StatusResponse(
        status="ready"
        if (llm_healthy or agent_mode) and has_master_resume
        else "setup_required",
        llm_configured=llm_configured,
        agent_mode=agent_mode,
        llm_healthy=llm_healthy,
        has_master_resume=has_master_resume,
        database_stats=db_stats,
        request_timeout_seconds=_request_timeout_seconds(config),
    )
