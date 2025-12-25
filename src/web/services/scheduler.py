"""
Scheduler Service
=================
Background task scheduler for automated video generation and uploads.
Uses APScheduler for reliable cron-like scheduling.
"""

import logging
from datetime import datetime, time, timedelta
from typing import Optional, Callable
import pytz

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..config import get_config
from ..database import get_db
from .video_manager import get_video_manager
from .generator import get_generator

logger = logging.getLogger(__name__)


class SchedulerService:
    """
    Manages scheduled tasks for video generation and uploads.

    Jobs:
    - Daily video generation at 4 AM MYT
    - Upload checker every minute (uploads when scheduled time arrives)
    """

    def __init__(self):
        self.config = get_config()
        self.tz = pytz.timezone(self.config.scheduler.timezone)
        self.scheduler = AsyncIOScheduler(timezone=self.tz)

        # Callbacks for notifications
        self._on_generation_complete: Optional[Callable] = None
        self._on_upload_complete: Optional[Callable] = None
        self._on_error: Optional[Callable] = None

    def set_callbacks(
        self,
        on_generation_complete: Callable = None,
        on_upload_complete: Callable = None,
        on_error: Callable = None,
    ):
        """Set callbacks for scheduler events."""
        self._on_generation_complete = on_generation_complete
        self._on_upload_complete = on_upload_complete
        self._on_error = on_error

    def start(self):
        """Start the scheduler with all jobs."""
        if self.scheduler.running:
            return

        # Job 1: Daily video generation at 4 AM MYT
        self.scheduler.add_job(
            self._daily_generation_job,
            CronTrigger(
                hour=self.config.scheduler.generation_hour,
                minute=self.config.scheduler.generation_minute,
                timezone=self.tz,
            ),
            id="daily_generation",
            name="Daily Video Generation",
            replace_existing=True,
        )

        # Job 2: Check for pending uploads every minute
        self.scheduler.add_job(
            self._upload_checker_job,
            IntervalTrigger(minutes=1),
            id="upload_checker",
            name="Upload Checker",
            replace_existing=True,
        )

        self.scheduler.start()
        logger.info("Scheduler started with jobs: daily_generation, upload_checker")

    def stop(self):
        """Stop the scheduler."""
        if self.scheduler.running:
            self.scheduler.shutdown()
            logger.info("Scheduler stopped")

    def get_next_generation_time(self) -> Optional[datetime]:
        """Get the next scheduled generation time."""
        job = self.scheduler.get_job("daily_generation")
        if job:
            return job.next_run_time
        return None

    def get_jobs(self) -> list:
        """Get all scheduled jobs."""
        return [
            {
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            }
            for job in self.scheduler.get_jobs()
        ]

    def trigger_generation_now(self):
        """Manually trigger video generation immediately."""
        logger.info("Manual generation triggered")
        self.scheduler.add_job(
            self._daily_generation_job,
            id="manual_generation",
            name="Manual Generation",
            replace_existing=True,
        )

    async def _daily_generation_job(self):
        """
        Daily job to generate a new video.
        Runs at 4 AM MYT.
        """
        logger.info("Starting daily video generation job")

        try:
            generator = get_generator()

            def on_complete(video):
                logger.info(f"Daily generation complete: {video['title']}")
                if self._on_generation_complete:
                    self._on_generation_complete(video)

            def on_error(error):
                logger.error(f"Daily generation failed: {error}")
                if self._on_error:
                    self._on_error("generation", error)

            # Start generation (runs in background thread)
            video_id = generator.generate_video(
                on_complete=on_complete,
                on_error=on_error,
            )

            logger.info(f"Generation started with video_id: {video_id}")

        except Exception as e:
            logger.error(f"Failed to start daily generation: {e}")
            if self._on_error:
                self._on_error("generation", str(e))

    async def _upload_checker_job(self):
        """
        Job to check for pending uploads and execute them.
        Runs every minute.
        """
        try:
            video_manager = get_video_manager()
            pending = video_manager.get_pending_uploads()

            if not pending:
                return

            for schedule in pending:
                video = schedule.get("videos")
                if not video:
                    continue

                logger.info(f"Upload due: {video['title']}")

                # Import here to avoid circular dependency
                from .youtube_uploader import get_youtube_uploader
                uploader = get_youtube_uploader()

                try:
                    result = await uploader.upload_video(video["id"])
                    logger.info(f"Upload complete: {result}")

                    if self._on_upload_complete:
                        self._on_upload_complete(video, result)

                except Exception as e:
                    logger.error(f"Upload failed for {video['id']}: {e}")
                    video_manager.mark_as_failed(video["id"], str(e))

                    if self._on_error:
                        self._on_error("upload", str(e))

        except Exception as e:
            logger.error(f"Upload checker job failed: {e}")

    def update_generation_time(self, hour: int, minute: int = 0):
        """Update the daily generation time."""
        self.scheduler.reschedule_job(
            "daily_generation",
            trigger=CronTrigger(
                hour=hour,
                minute=minute,
                timezone=self.tz,
            ),
        )
        logger.info(f"Generation time updated to {hour:02d}:{minute:02d}")


# Global instance (lazy loaded)
_scheduler: Optional[SchedulerService] = None


def get_scheduler() -> SchedulerService:
    """Get the global scheduler service instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = SchedulerService()
    return _scheduler
