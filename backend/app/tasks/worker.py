"""ARQ background worker configuration.

Run with:
    python -m arq app.tasks.worker.WorkerSettings
"""
from __future__ import annotations

from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


async def startup(ctx: dict) -> None:
    """Worker startup: configure logging and shared resources."""
    configure_logging()
    logger.info("ARQ worker starting up")

    # Shared SQLAlchemy engine — injected into ctx for task use
    from app.infrastructure.database.engine import get_engine
    ctx["engine"] = get_engine()
    logger.info("ARQ worker startup complete")


async def shutdown(ctx: dict) -> None:
    """Worker shutdown: dispose shared resources."""
    from app.infrastructure.database.engine import dispose_engine
    await dispose_engine()
    logger.info("ARQ worker shutdown complete")


# ── Task imports (uncomment as phases are implemented) ──────────────────
# from app.tasks.analysis_task import portfolio_analysis
# from app.tasks.market_data_task import refresh_price_history
# from app.tasks.health_score_task import compute_health_scores
# from app.tasks.report_task import generate_report


class WorkerSettings:
    """ARQ worker configuration."""

    # Redis connection
    redis_settings = RedisSettings.from_dsn(settings.redis_url)

    # Lifecycle hooks
    on_startup = startup
    on_shutdown = shutdown

    # Registered task functions (populated as phases are implemented)
    functions: list = [
        # portfolio_analysis,
        # refresh_price_history,
        # compute_health_scores,
        # generate_report,
    ]

    # Cron jobs (populated as phases are implemented)
    cron_jobs: list = [
        # cron(refresh_price_history, hour={18}, minute={30}),  # 6:30 PM UTC daily
        # cron(compute_health_scores, hour={19}, minute={0}),   # 7:00 PM UTC daily
    ]

    # Worker configuration
    max_jobs: int = settings.arq_max_jobs
    job_timeout: int = settings.arq_job_timeout
    keep_result: int = 3600        # Keep result in Redis for 1 hour
    keep_result_forever: bool = False
    retry_jobs: bool = True
    max_tries: int = 1             # Analysis tasks are not retried automatically
    queue_name: str = "arq:queue"
