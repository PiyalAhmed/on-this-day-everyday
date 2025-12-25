"""
File-Based Video Manager
========================
Manages videos by reading directly from the output folder JSON files.
Does not rely on database for video metadata - the JSON files are the source of truth.
"""

import json
import logging
import uuid
from datetime import datetime, date
from pathlib import Path
from typing import Optional, List, Dict, Any

import pytz

from ..config import get_config

logger = logging.getLogger(__name__)


class FileVideoManager:
    """
    Manages video records by reading directly from output folder JSON files.

    The JSON files in each date folder (e.g., "18 Dec 2025/*.json") are the
    source of truth for video metadata. This manager:
    - Reads video info from JSON files
    - Updates JSON files when status changes
    - Does not require database for video operations
    """

    def __init__(self):
        self.config = get_config()
        self.tz = pytz.timezone(self.config.scheduler.timezone)
        self.output_dir = self.config.output_dir

    def _parse_date_folder(self, folder_name: str) -> Optional[date]:
        """Parse date from folder name (e.g., '18 Dec 2025')."""
        try:
            return datetime.strptime(folder_name, "%d %b %Y").date()
        except ValueError:
            return None

    def _format_date_folder(self, d: date) -> str:
        """Format date to folder name (e.g., '18 Dec 2025')."""
        return d.strftime("%d %b %Y")

    def _load_video_json(self, json_path: Path) -> Optional[Dict[str, Any]]:
        """Load video metadata from JSON file."""
        try:
            with open(json_path, "r") as f:
                data = json.load(f)
            return data
        except Exception as e:
            logger.error(f"Error loading JSON {json_path}: {e}")
            return None

    def _save_video_json(self, json_path: Path, data: Dict[str, Any]) -> bool:
        """Save video metadata to JSON file."""
        try:
            with open(json_path, "w") as f:
                json.dump(data, f, indent=2, default=str)
            return True
        except Exception as e:
            logger.error(f"Error saving JSON {json_path}: {e}")
            return False

    def _json_to_video(self, json_path: Path, gen_date: date) -> Dict[str, Any]:
        """Convert JSON file to video dict with standardized fields."""
        data = self._load_video_json(json_path)
        if not data:
            return None

        video_path = json_path.with_suffix(".mp4")

        # Generate a consistent ID from the file path
        video_id = data.get("id") or str(uuid.uuid5(uuid.NAMESPACE_URL, str(json_path)))

        # Determine status from JSON fields
        status = "pending"
        if data.get("uploaded"):
            status = "uploaded"
        elif data.get("scheduled"):
            status = "scheduled"
        elif data.get("rejected"):
            status = "rejected"

        # Get the date folder name for URL construction
        date_folder = self._format_date_folder(gen_date)

        return {
            "id": video_id,
            "title": data.get("title", json_path.stem),
            "description": data.get("description"),
            "tags": data.get("tags", []),
            "hashtags": data.get("hashtags", []),
            "video_path": str(video_path),
            "metadata_path": str(json_path),
            "generation_date": gen_date.isoformat(),
            "date_folder": date_folder,  # For URL construction (e.g., "18 Dec 2025")
            "status": status,
            "duration_seconds": data.get("duration_seconds"),
            "source_url": data.get("source_url"),
            "source_title": data.get("source_title"),
            "fact_checked": data.get("fact_checked", False),
            "script_json": data,
            "generated_at": data.get("generated_at"),
            "scheduled_at": data.get("scheduled_at"),
            "uploaded_at": data.get("uploaded_at"),
            "youtube_video_id": data.get("youtube_video_id"),
            "youtube_url": data.get("youtube_url"),
            "video_filename": data.get("video_filename", video_path.name),
            # Additional fields expected by templates
            "regeneration_count": data.get("regeneration_count", 0),
            "rejection_reason": data.get("rejection_reason"),
            "rejected_at": data.get("rejected_at"),
            "parent_video_id": data.get("parent_video_id"),
            "thumbnail_path": data.get("thumbnail_path"),
            "created_at": data.get("created_at", data.get("generated_at")),
            "updated_at": data.get("updated_at", data.get("generated_at")),
        }

    def get_videos_for_date(self, generation_date: date) -> List[Dict[str, Any]]:
        """Get all videos for a specific date from the output folder."""
        date_folder = self.output_dir / self._format_date_folder(generation_date)

        if not date_folder.exists():
            return []

        videos = []
        for json_file in date_folder.glob("*.json"):
            video_path = json_file.with_suffix(".mp4")
            if not video_path.exists():
                continue

            video = self._json_to_video(json_file, generation_date)
            if video:
                videos.append(video)

        # Sort by generated_at descending
        videos.sort(key=lambda v: v.get("generated_at", ""), reverse=True)
        return videos

    def get_todays_videos(self) -> List[Dict[str, Any]]:
        """Get all videos generated today."""
        today = datetime.now(self.tz).date()
        return self.get_videos_for_date(today)

    def get_all_videos(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """Get all videos from all date folders."""
        all_videos = []

        if not self.output_dir.exists():
            return []

        # Iterate through date folders
        for date_folder in sorted(self.output_dir.iterdir(), reverse=True):
            if not date_folder.is_dir() or date_folder.name.startswith("."):
                continue

            gen_date = self._parse_date_folder(date_folder.name)
            if not gen_date:
                continue

            videos = self.get_videos_for_date(gen_date)
            all_videos.extend(videos)

        # Apply pagination
        return all_videos[offset:offset + limit]

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Get a single video by ID."""
        # Search through all date folders
        for date_folder in self.output_dir.iterdir():
            if not date_folder.is_dir() or date_folder.name.startswith("."):
                continue

            gen_date = self._parse_date_folder(date_folder.name)
            if not gen_date:
                continue

            for json_file in date_folder.glob("*.json"):
                video = self._json_to_video(json_file, gen_date)
                if video and video["id"] == video_id:
                    return video

        return None

    def get_video_by_filename(self, filename: str, generation_date: date) -> Optional[Dict[str, Any]]:
        """Get a video by its filename and date."""
        date_folder = self.output_dir / self._format_date_folder(generation_date)

        # Try to find JSON file matching the filename
        json_name = Path(filename).stem + ".json"
        json_path = date_folder / json_name

        if json_path.exists():
            return self._json_to_video(json_path, generation_date)

        return None

    def update_video_json(self, video_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update a video's JSON file with new data."""
        video = self.get_video(video_id)
        if not video:
            return None

        json_path = Path(video["metadata_path"])
        if not json_path.exists():
            return None

        # Load current data
        data = self._load_video_json(json_path)
        if not data:
            return None

        # Apply updates
        data.update(updates)

        # Save back
        if self._save_video_json(json_path, data):
            gen_date = date.fromisoformat(video["generation_date"])
            return self._json_to_video(json_path, gen_date)

        return None

    def mark_as_uploaded(
        self,
        video_id: str,
        youtube_video_id: str,
        youtube_url: str
    ) -> Optional[Dict[str, Any]]:
        """Mark a video as uploaded in its JSON file."""
        return self.update_video_json(video_id, {
            "uploaded": True,
            "youtube_video_id": youtube_video_id,
            "youtube_url": youtube_url,
            "uploaded_at": datetime.utcnow().isoformat(),
        })

    def mark_as_scheduled(
        self,
        video_id: str,
        scheduled_at: datetime
    ) -> Optional[Dict[str, Any]]:
        """Mark a video as scheduled in its JSON file."""
        return self.update_video_json(video_id, {
            "scheduled": True,
            "scheduled_at": scheduled_at.isoformat(),
        })

    def mark_as_rejected(
        self,
        video_id: str,
        reason: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Mark a video as rejected in its JSON file."""
        updates = {
            "rejected": True,
            "rejected_at": datetime.utcnow().isoformat(),
        }
        if reason:
            updates["rejection_reason"] = reason

        return self.update_video_json(video_id, updates)

    def get_stats(self) -> Dict[str, Any]:
        """Get video statistics from the output folder."""
        today = datetime.now(self.tz).date()
        today_videos = self.get_videos_for_date(today)

        # Count statuses
        pending = sum(1 for v in today_videos if v["status"] == "pending")
        scheduled = sum(1 for v in today_videos if v["status"] == "scheduled")
        uploaded = sum(1 for v in today_videos if v["status"] == "uploaded")
        rejected = sum(1 for v in today_videos if v["status"] == "rejected")

        # Count all-time uploaded
        all_videos = self.get_all_videos(limit=1000)
        total_uploaded = sum(1 for v in all_videos if v["status"] == "uploaded")

        return {
            "today": today.isoformat(),
            "total_videos_today": len(today_videos),
            "pending_today": pending,
            "scheduled_today": scheduled,
            "uploaded_today": uploaded,
            "rejected_today": rejected,
            "total_uploaded_all_time": total_uploaded,
        }

    def get_todays_scheduled_video(self) -> Optional[Dict[str, Any]]:
        """Get today's scheduled video if any."""
        today_videos = self.get_todays_videos()

        for video in today_videos:
            if video["status"] == "scheduled":
                return video

        return None


# Global instance (lazy loaded)
_file_video_manager: Optional[FileVideoManager] = None


def get_file_video_manager() -> FileVideoManager:
    """Get the global file video manager instance."""
    global _file_video_manager
    if _file_video_manager is None:
        _file_video_manager = FileVideoManager()
    return _file_video_manager
