"""
Chronous Web Application
========================
FastAPI application for the Chronous web dashboard.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from .config import get_config
from .routes import dashboard_router, api_router, youtube_router
from .services.scheduler import get_scheduler
from .services.video_manager import get_video_manager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    Starts the scheduler on startup and stops it on shutdown.
    """
    # Startup
    logger.info("Starting Chronous Web Dashboard...")

    # Start the scheduler
    scheduler = get_scheduler()
    scheduler.start()

    # Sync videos from output folder on startup
    try:
        video_manager = get_video_manager()
        count = video_manager.sync_from_output_folder()
        if count > 0:
            logger.info(f"Synced {count} videos from output folder")
    except Exception as e:
        logger.warning(f"Failed to sync videos on startup: {e}")

    logger.info("Chronous Web Dashboard started successfully")

    yield

    # Shutdown
    logger.info("Shutting down Chronous Web Dashboard...")
    scheduler.stop()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    config = get_config()

    app = FastAPI(
        title="Chronous Dashboard",
        description="Web dashboard for automated YouTube Shorts video generation",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS middleware (for development)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount static files
    static_dir = Path(__file__).parent.parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Include routers
    app.include_router(dashboard_router)
    app.include_router(api_router)
    app.include_router(youtube_router)

    return app


# Create the app instance
app = create_app()
