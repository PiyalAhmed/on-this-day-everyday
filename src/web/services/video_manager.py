"""
Video Manager Service
=====================
Handles all video-related business logic including CRUD operations,
status management, scheduling, and file synchronization.
"""

import json
import os
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any
import pytz

from ..config import get_config
from ..database import get_db, Database
from ..models import (
    Video,
    VideoCreate,
    VideoUpdate,
    VideoStatus,
    ScheduleStatus,
)


class VideoManager:
    """Manages video records and their lifecycle."""

    def __init__(self, db: Database = None):
        self.db = db or get_db()
        self.config = get_config()
        self.tz = pytz.timezone(self.config.scheduler.timezone)

    # ==========================================
    # VIDEO CRUD
    # ==========================================

    def get_all_videos(
        self,
        limit: int = 50,
        offset: int = 0,
        status: Optional[VideoStatus] = None,
        generation_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        """Get all videos with optional filtering."""
        return self.db.get_all_videos(
            limit=limit,
            offset=offset,
            status=status.value if status else None,
            generation_date=generation_date,
        )

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Get a single video by ID."""
        return self.db.get_video(video_id)

    def get_videos_for_date(self, generation_date: date) -> List[Dict[str, Any]]:
        """Get all videos generated for a specific date."""
        return self.db.get_videos_for_date(generation_date)

    def get_todays_videos(self) -> List[Dict[str, Any]]:
        """Get all videos generated today."""
        today = datetime.now(self.tz).date()
        return self.get_videos_for_date(today)

    def create_video(self, video_data: VideoCreate) -> Dict[str, Any]:
        """Create a new video record."""
        data = video_data.model_dump()
        # Convert date to string for JSON
        data["generation_date"] = data["generation_date"].isoformat()
        data["status"] = data["status"].value
        return self.db.create_video(data)

    def update_video(self, video_id: str, updates: VideoUpdate) -> Dict[str, Any]:
        """Update a video record."""
        data = updates.model_dump(exclude_unset=True)
        if "status" in data and data["status"]:
            data["status"] = data["status"].value
        return self.db.update_video(video_id, data)

    def delete_video(self, video_id: str) -> bool:
        """
        Delete a video record and optionally the file.
        Only allows deletion if video is not scheduled.
        """
        video = self.get_video(video_id)
        if not video:
            return False

        if video["status"] == VideoStatus.SCHEDULED.value:
            raise ValueError("Cannot delete a scheduled video. Reject it first.")

        # Delete the schedule if exists
        gen_date = date.fromisoformat(video["generation_date"])
        self.db.delete_schedule_for_date(gen_date)

        # Delete video record
        return self.db.delete_video(video_id)

    def delete_video_file(self, video_id: str) -> bool:
        """Delete the video file from disk."""
        video = self.get_video(video_id)
        if not video:
            return False

        video_path = Path(video["video_path"])
        if video_path.exists():
            video_path.unlink()

        # Also delete metadata file if exists
        if video.get("metadata_path"):
            metadata_path = Path(video["metadata_path"])
            if metadata_path.exists():
                metadata_path.unlink()

        return True

    # ==========================================
    # STATUS MANAGEMENT
    # ==========================================

    def approve_video(
        self,
        video_id: str,
        scheduled_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Approve a video and schedule it for upload.
        Only one video can be scheduled per day.
        """
        video = self.get_video(video_id)
        if not video:
            raise ValueError("Video not found")

        if video["status"] not in [VideoStatus.PENDING.value, VideoStatus.REJECTED.value]:
            raise ValueError(f"Cannot approve video with status: {video['status']}")

        gen_date = date.fromisoformat(video["generation_date"])

        # Check if another video is already scheduled for this date
        existing_schedule = self.db.get_schedule_for_date(gen_date)
        if existing_schedule and existing_schedule.get("video_id") != video_id:
            raise ValueError(
                f"Another video is already scheduled for {gen_date}. "
                "Reject that video first."
            )

        # Generate random upload time if not provided
        if not scheduled_time:
            scheduled_time = self._get_random_upload_time(gen_date)

        # Update video status
        self.db.update_video(video_id, {
            "status": VideoStatus.SCHEDULED.value,
            "scheduled_at": scheduled_time.isoformat(),
        })

        # Create or update schedule
        if existing_schedule:
            self.db.update_schedule(existing_schedule["id"], {
                "scheduled_time": scheduled_time.isoformat(),
                "status": ScheduleStatus.PENDING.value,
            })
        else:
            self.db.create_schedule({
                "video_id": video_id,
                "scheduled_date": gen_date.isoformat(),
                "scheduled_time": scheduled_time.isoformat(),
                "status": ScheduleStatus.PENDING.value,
            })

        return self.get_video(video_id)

    def reject_video(
        self,
        video_id: str,
        reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """Reject a video."""
        video = self.get_video(video_id)
        if not video:
            raise ValueError("Video not found")

        if video["status"] == VideoStatus.UPLOADED.value:
            raise ValueError("Cannot reject an uploaded video")

        gen_date = date.fromisoformat(video["generation_date"])

        # If video was scheduled, remove from schedule
        if video["status"] == VideoStatus.SCHEDULED.value:
            self.db.delete_schedule_for_date(gen_date)

        # Update video status
        self.db.update_video(video_id, {
            "status": VideoStatus.REJECTED.value,
            "rejected_at": datetime.utcnow().isoformat(),
            "rejection_reason": reason,
            "scheduled_at": None,
        })

        return self.get_video(video_id)

    def reschedule_video(
        self,
        video_id: str,
        new_time: datetime
    ) -> Dict[str, Any]:
        """Reschedule a video's upload time."""
        video = self.get_video(video_id)
        if not video:
            raise ValueError("Video not found")

        if video["status"] != VideoStatus.SCHEDULED.value:
            raise ValueError("Can only reschedule scheduled videos")

        gen_date = date.fromisoformat(video["generation_date"])

        # Update video
        self.db.update_video(video_id, {
            "scheduled_at": new_time.isoformat(),
        })

        # Update schedule
        schedule = self.db.get_schedule_for_date(gen_date)
        if schedule:
            self.db.update_schedule(schedule["id"], {
                "scheduled_time": new_time.isoformat(),
            })

        return self.get_video(video_id)

    def mark_as_uploaded(
        self,
        video_id: str,
        youtube_video_id: str,
        youtube_url: str
    ) -> Dict[str, Any]:
        """Mark a video as successfully uploaded."""
        video = self.get_video(video_id)
        if not video:
            raise ValueError("Video not found")

        gen_date = date.fromisoformat(video["generation_date"])

        # Update video
        self.db.update_video(video_id, {
            "status": VideoStatus.UPLOADED.value,
            "uploaded_at": datetime.utcnow().isoformat(),
            "youtube_video_id": youtube_video_id,
            "youtube_url": youtube_url,
        })

        # Update schedule
        schedule = self.db.get_schedule_for_date(gen_date)
        if schedule:
            self.db.update_schedule(schedule["id"], {
                "status": ScheduleStatus.COMPLETED.value,
                "uploaded_at": datetime.utcnow().isoformat(),
            })

        return self.get_video(video_id)

    def mark_as_failed(
        self,
        video_id: str,
        error_message: str
    ) -> Dict[str, Any]:
        """Mark a video upload as failed."""
        video = self.get_video(video_id)
        if not video:
            raise ValueError("Video not found")

        gen_date = date.fromisoformat(video["generation_date"])

        # Update video
        self.db.update_video(video_id, {
            "status": VideoStatus.FAILED.value,
        })

        # Update schedule
        schedule = self.db.get_schedule_for_date(gen_date)
        if schedule:
            self.db.update_schedule(schedule["id"], {
                "status": ScheduleStatus.FAILED.value,
                "error_message": error_message,
            })

        return self.get_video(video_id)

    # ==========================================
    # SCHEDULE QUERIES
    # ==========================================

    def get_scheduled_video_for_date(self, scheduled_date: date) -> Optional[Dict[str, Any]]:
        """Get the video scheduled for a specific date."""
        return self.db.get_scheduled_video_for_date(scheduled_date)

    def get_todays_scheduled_video(self) -> Optional[Dict[str, Any]]:
        """Get today's scheduled video."""
        today = datetime.now(self.tz).date()
        return self.get_scheduled_video_for_date(today)

    def get_pending_uploads(self) -> List[Dict[str, Any]]:
        """Get all pending uploads that are due for upload."""
        return self.db.get_pending_uploads()

    # ==========================================
    # FILE SYNCHRONIZATION
    # ==========================================

    def sync_from_output_folder(self) -> int:
        """
        Sync videos from the output folder to the database.
        Returns the number of new videos added.
        """
        count = 0
        output_dir = self.config.output_dir

        if not output_dir.exists():
            return 0

        # Iterate through date folders
        for date_folder in output_dir.iterdir():
            if not date_folder.is_dir() or date_folder.name.startswith("."):
                continue

            # Parse date from folder name (e.g., "18 Dec 2025")
            try:
                gen_date = datetime.strptime(date_folder.name, "%d %b %Y").date()
            except ValueError:
                continue

            # Find all JSON metadata files
            for json_file in date_folder.glob("*.json"):
                video_file = json_file.with_suffix(".mp4")
                if not video_file.exists():
                    continue

                # Check if already in database
                existing = self.db.get_all_videos(
                    status=None,
                    generation_date=gen_date,
                )
                existing_paths = [v["video_path"] for v in existing] if existing else []
                if str(video_file) in existing_paths:
                    continue

                # Load metadata
                with open(json_file) as f:
                    metadata = json.load(f)

                # Create video record
                video_create = VideoCreate(
                    title=metadata.get("title", video_file.stem),
                    description=metadata.get("description"),
                    tags=metadata.get("tags", []),
                    hashtags=metadata.get("hashtags", []),
                    video_path=str(video_file),
                    metadata_path=str(json_file),
                    generation_date=gen_date,
                    status=VideoStatus.PENDING,
                    duration_seconds=metadata.get("duration_seconds"),
                    source_url=metadata.get("source_url"),
                    source_title=metadata.get("source_title"),
                    fact_checked=metadata.get("fact_checked", False),
                    script_json=metadata,
                )

                self.create_video(video_create)
                count += 1

        return count

    # ==========================================
    # HELPERS
    # ==========================================

    def _get_random_upload_time(self, for_date: date) -> datetime:
        """
        Generate a random upload time within the optimal window.
        YouTube Shorts optimal: 5 PM - 8 PM local time
        """
        start_hour = self.config.scheduler.upload_start_hour
        start_minute = self.config.scheduler.upload_start_minute
        end_hour = self.config.scheduler.upload_end_hour
        end_minute = self.config.scheduler.upload_end_minute

        # Calculate total minutes in the window
        start_total = start_hour * 60 + start_minute
        end_total = end_hour * 60 + end_minute
        window_minutes = end_total - start_total

        # Pick a random minute offset
        random_offset = random.randint(0, window_minutes)

        # Create the scheduled datetime
        scheduled_time = datetime.combine(
            for_date,
            time(hour=start_hour, minute=start_minute)
        )
        scheduled_time = self.tz.localize(scheduled_time)
        scheduled_time += timedelta(minutes=random_offset)

        return scheduled_time

    def get_stats(self) -> Dict[str, Any]:
        """Get video statistics."""
        today = datetime.now(self.tz).date()
        today_videos = self.get_videos_for_date(today)

        all_uploaded = self.db.get_all_videos(status=VideoStatus.UPLOADED.value, limit=1000)

        return {
            "today": today.isoformat(),
            "total_videos_today": len(today_videos),
            "uploaded_today": sum(1 for v in today_videos if v["status"] == VideoStatus.UPLOADED.value),
            "pending_today": sum(1 for v in today_videos if v["status"] == VideoStatus.PENDING.value),
            "scheduled_today": sum(1 for v in today_videos if v["status"] == VideoStatus.SCHEDULED.value),
            "rejected_today": sum(1 for v in today_videos if v["status"] == VideoStatus.REJECTED.value),
            "total_uploaded_all_time": len(all_uploaded),
        }


# Global instance (lazy loaded)
_video_manager: Optional[VideoManager] = None


def get_video_manager() -> VideoManager:
    """Get the global video manager instance."""
    global _video_manager
    if _video_manager is None:
        _video_manager = VideoManager()
    return _video_manager
