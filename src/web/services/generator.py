"""
Generator Service
=================
Wraps the Chronos video generation pipeline for use by the web interface.
Handles generation, regeneration, and status tracking.
"""

import json
import logging
import sys
import threading
import traceback
from datetime import date, datetime
from pathlib import Path
from typing import Optional, Dict, Any, Callable
import pytz

# Add src directory to path for Chronos imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ..config import get_config
from ..database import get_db, Database
from ..models import VideoCreate, VideoStatus
from .video_manager import get_video_manager


class GeneratorService:
    """
    Service for generating videos using the Chronos pipeline.
    Wraps the main.py Chronos class and resume_pipeline.py functionality.
    """

    def __init__(self, db: Database = None):
        self.db = db or get_db()
        self.config = get_config()
        self.tz = pytz.timezone(self.config.scheduler.timezone)
        self.logger = logging.getLogger("chronos.generator")
        self._chronos = None
        self._chronos_config = None
        self._current_generation = None  # Track ongoing generation
        self._generation_lock = threading.Lock()
        self._cancel_flag = False

    def _get_chronos(self):
        """Lazy load the Chronos instance."""
        if self._chronos is None:
            from utils import load_config
            from main import Chronos

            self._chronos_config = load_config()
            self._chronos = Chronos(self._chronos_config)

        return self._chronos, self._chronos_config

    def generate_video(
        self,
        generation_date: Optional[date] = None,
        specific_event: Optional[str] = None,
        on_complete: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        Generate a new video.

        Args:
            generation_date: The date this video is for (defaults to today)
            specific_event: Specific historical event to cover
            on_complete: Callback when generation completes
            on_error: Callback when generation fails

        Returns:
            The video ID of the created record (status will be 'generating')
        """
        # Check if generation is already in progress
        with self._generation_lock:
            if self._current_generation and self._current_generation.get("is_active"):
                raise ValueError("A video is already being generated. Please wait or cancel the current generation.")

        if generation_date is None:
            generation_date = datetime.now(self.tz).date()

        # Create a placeholder video record
        video_manager = get_video_manager()
        placeholder = video_manager.create_video(VideoCreate(
            title="Generating...",
            video_path="",  # Will be updated after generation
            generation_date=generation_date,
            status=VideoStatus.GENERATING,
        ))
        video_id = placeholder["id"]

        # Log the start
        self.db.log_generation(
            action="generate",
            status="started",
            video_id=video_id,
        )

        # Set current generation status
        with self._generation_lock:
            self._current_generation = {
                "video_id": video_id,
                "is_active": True,
                "started_at": datetime.now(self.tz).isoformat(),
                "generation_date": generation_date.isoformat(),
                "current_step": "Starting generation...",
                "progress": 0,
            }
            self._cancel_flag = False

        # Run generation in a background thread
        thread = threading.Thread(
            target=self._run_generation,
            args=(video_id, generation_date, specific_event, on_complete, on_error),
            daemon=True,
        )
        thread.start()

        return video_id

    def _run_generation(
        self,
        video_id: str,
        generation_date: date,
        specific_event: Optional[str],
        on_complete: Optional[Callable],
        on_error: Optional[Callable],
    ):
        """Run the actual generation in a background thread."""
        start_time = datetime.now()
        video_manager = get_video_manager()

        # Progress callback to update UI in real-time
        def progress_callback(step_name: str, progress_percent: int):
            with self._generation_lock:
                if self._current_generation:
                    self._current_generation["current_step"] = step_name
                    self._current_generation["progress"] = progress_percent

        try:
            chronos, config = self._get_chronos()

            # Generate the video with progress callback
            video_path, metadata_path = chronos.generate(
                specific_event=specific_event,
                progress_callback=progress_callback
            )

            # Check if cancelled
            if self._cancel_flag:
                raise Exception("Generation cancelled by user")

            # Load metadata
            with open(metadata_path) as f:
                metadata = json.load(f)

            # Update the video record
            self.db.update_video(video_id, {
                "title": metadata.get("title", video_path.stem),
                "description": metadata.get("description"),
                "tags": metadata.get("tags", []),
                "hashtags": metadata.get("hashtags", []),
                "video_path": str(video_path),
                "metadata_path": str(metadata_path),
                "status": VideoStatus.PENDING.value,
                "duration_seconds": metadata.get("duration_seconds"),
                "source_url": metadata.get("source_url"),
                "source_title": metadata.get("source_title"),
                "fact_checked": metadata.get("fact_checked", False),
                "script_json": metadata,
                "generated_at": datetime.utcnow().isoformat(),
            })

            # Log completion
            duration = (datetime.now() - start_time).total_seconds()
            self.db.log_generation(
                action="generate",
                status="completed",
                video_id=video_id,
                duration_seconds=duration,
            )

            # Clear generation status
            with self._generation_lock:
                self._current_generation["is_active"] = False
                self._current_generation["current_step"] = "Complete"
                self._current_generation["progress"] = 100

            if on_complete:
                video = video_manager.get_video(video_id)
                on_complete(video)

        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"

            # Create a failed video JSON file in output folder
            # This ensures failed videos appear in the UI
            try:
                from utils import load_config, get_dated_output_folder

                config_obj = load_config()
                output_folder = get_dated_output_folder(config_obj)

                # Create minimal JSON file for failed video
                failed_video_data = {
                    "id": video_id,
                    "title": "Generation Failed",
                    "status": "failed",
                    "error_message": error_msg,
                    "generation_date": generation_date.isoformat(),
                    "generated_at": datetime.utcnow().isoformat(),
                    "video_file": "",
                    "video_filename": "",
                }

                # Save to JSON file
                json_path = output_folder / f"FAILED_{video_id[:8]}.json"
                with open(json_path, 'w') as f:
                    json.dump(failed_video_data, f, indent=2)

                self.logger.info(f"Created failed video record: {json_path}")
            except Exception as json_error:
                self.logger.error(f"Failed to create failed video JSON: {json_error}")

            # Update video to failed in database
            self.db.update_video(video_id, {
                "status": VideoStatus.FAILED.value,
            })

            # Clear generation status
            with self._generation_lock:
                if self._current_generation:
                    self._current_generation["is_active"] = False
                    self._current_generation["current_step"] = f"Failed: {error_msg}"
                    self._current_generation["progress"] = 0

            # Log failure
            duration = (datetime.now() - start_time).total_seconds()
            self.db.log_generation(
                action="generate",
                status="failed",
                video_id=video_id,
                error_message=error_msg,
                duration_seconds=duration,
            )

            if on_error:
                on_error(error_msg)

            # Re-raise for logging
            traceback.print_exc()

    def regenerate_video(
        self,
        video_id: str,
        from_step: Optional[int] = None,
        on_complete: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        Regenerate a video, optionally from a specific step.

        Args:
            video_id: The video to regenerate
            from_step: Step to regenerate from (1-9). If None, full regeneration.
            on_complete: Callback when generation completes
            on_error: Callback when generation fails

        Returns:
            The new video ID
        """
        video_manager = get_video_manager()
        original = video_manager.get_video(video_id)

        if not original:
            raise ValueError("Video not found")

        generation_date = date.fromisoformat(original["generation_date"])

        # Create a new video record linked to the original
        new_video = video_manager.create_video(VideoCreate(
            title="Regenerating...",
            video_path="",
            generation_date=generation_date,
            status=VideoStatus.GENERATING,
        ))
        new_video_id = new_video["id"]

        # Update with parent reference
        self.db.update_video(new_video_id, {
            "parent_video_id": video_id,
            "regeneration_count": original.get("regeneration_count", 0) + 1,
        })

        # Log the start
        action = "regenerate" if from_step is None else "regenerate_from_step"
        self.db.log_generation(
            action=action,
            status="started",
            video_id=new_video_id,
            step_from=from_step,
        )

        # Run regeneration in background thread
        thread = threading.Thread(
            target=self._run_regeneration,
            args=(new_video_id, from_step, on_complete, on_error),
            daemon=True,
        )
        thread.start()

        return new_video_id

    def _run_regeneration(
        self,
        video_id: str,
        from_step: Optional[int],
        on_complete: Optional[Callable],
        on_error: Optional[Callable],
    ):
        """Run the actual regeneration in a background thread."""
        start_time = datetime.now()
        video_manager = get_video_manager()

        try:
            if from_step is None:
                # Full regeneration - just call generate
                chronos, config = self._get_chronos()
                video_path, metadata_path = chronos.generate()
            else:
                # Partial regeneration using resume_pipeline
                from resume_pipeline import resume_pipeline
                from utils import load_config

                config = load_config()
                video_path, metadata_path = resume_pipeline(config, from_step=from_step)

            # Load metadata
            with open(metadata_path) as f:
                metadata = json.load(f)

            # Update the video record
            self.db.update_video(video_id, {
                "title": metadata.get("title", video_path.stem),
                "description": metadata.get("description"),
                "tags": metadata.get("tags", []),
                "hashtags": metadata.get("hashtags", []),
                "video_path": str(video_path),
                "metadata_path": str(metadata_path),
                "status": VideoStatus.PENDING.value,
                "duration_seconds": metadata.get("duration_seconds"),
                "source_url": metadata.get("source_url"),
                "source_title": metadata.get("source_title"),
                "fact_checked": metadata.get("fact_checked", False),
                "script_json": metadata,
                "generated_at": datetime.utcnow().isoformat(),
            })

            # Log completion
            action = "regenerate" if from_step is None else "regenerate_from_step"
            duration = (datetime.now() - start_time).total_seconds()
            self.db.log_generation(
                action=action,
                status="completed",
                video_id=video_id,
                step_from=from_step,
                duration_seconds=duration,
            )

            if on_complete:
                video = video_manager.get_video(video_id)
                on_complete(video)

        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"

            # Update video to failed
            self.db.update_video(video_id, {
                "status": VideoStatus.FAILED.value,
            })

            # Log failure
            action = "regenerate" if from_step is None else "regenerate_from_step"
            duration = (datetime.now() - start_time).total_seconds()
            self.db.log_generation(
                action=action,
                status="failed",
                video_id=video_id,
                step_from=from_step,
                error_message=error_msg,
                duration_seconds=duration,
            )

            if on_error:
                on_error(error_msg)

            traceback.print_exc()

    def get_pipeline_steps(self) -> Dict[int, str]:
        """Get the list of pipeline steps for partial regeneration."""
        return {
            1: "Script Generation (GPT-4o)",
            2: "Voiceover Generation (ElevenLabs)",
            3: "Duration Calculation",
            4: "BGM Generation (TangoFlux)",
            5: "SFX Generation (TangoFlux)",
            6: "Visual Generation (DALL-E 3)",
            7: "Audio Mixing",
            8: "Ken Burns Effects",
            9: "Final Rendering",
        }

    def get_recent_logs(self, limit: int = 20) -> list:
        """Get recent generation logs."""
        return self.db.get_recent_logs(limit=limit)

    def get_generation_status(self) -> Dict[str, Any]:
        """Get the current generation status."""
        with self._generation_lock:
            if not self._current_generation:
                return {
                    "is_generating": False,
                    "message": "No generation in progress"
                }

            return {
                "is_generating": self._current_generation.get("is_active", False),
                "video_id": self._current_generation.get("video_id"),
                "started_at": self._current_generation.get("started_at"),
                "generation_date": self._current_generation.get("generation_date"),
                "current_step": self._current_generation.get("current_step"),
                "progress": self._current_generation.get("progress", 0),
            }

    def cancel_generation(self) -> Dict[str, Any]:
        """Cancel the current generation."""
        with self._generation_lock:
            if not self._current_generation or not self._current_generation.get("is_active"):
                return {
                    "success": False,
                    "message": "No active generation to cancel"
                }

            self._cancel_flag = True
            video_id = self._current_generation.get("video_id")

            # Immediately mark as inactive so UI updates correctly
            self._current_generation["is_active"] = False
            self._current_generation["current_step"] = "Cancelled"
            self._current_generation["progress"] = 0

            return {
                "success": True,
                "message": "Generation cancelled successfully",
                "video_id": video_id
            }


# Global instance (lazy loaded)
_generator: Optional[GeneratorService] = None


def get_generator() -> GeneratorService:
    """Get the global generator service instance."""
    global _generator
    if _generator is None:
        _generator = GeneratorService()
    return _generator
