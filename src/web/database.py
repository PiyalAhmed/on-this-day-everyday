"""
Supabase Database Client
========================
Provides a wrapper around the Supabase client with helper methods
for common database operations.
"""

from datetime import date, datetime
from typing import Optional, List, Dict, Any
from supabase import create_client, Client

from .config import get_config


class Database:
    """Wrapper around Supabase client with helper methods."""

    def __init__(self):
        config = get_config()
        self.client: Client = create_client(
            config.supabase.url,
            config.supabase.key
        )

    # ==========================================
    # VIDEO OPERATIONS
    # ==========================================

    def get_all_videos(
        self,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None,
        generation_date: Optional[date] = None,
        order_by: str = "created_at",
        ascending: bool = False
    ) -> List[Dict[str, Any]]:
        """Get all videos with optional filtering."""
        query = self.client.table("videos").select("*")

        if status:
            query = query.eq("status", status)

        if generation_date:
            query = query.eq("generation_date", generation_date.isoformat())

        query = query.order(order_by, desc=not ascending)
        query = query.range(offset, offset + limit - 1)

        response = query.execute()
        return response.data

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Get a single video by ID."""
        response = self.client.table("videos").select("*").eq("id", video_id).limit(1).execute()
        return response.data[0] if response.data else None

    def get_videos_for_date(self, generation_date: date) -> List[Dict[str, Any]]:
        """Get all videos generated for a specific date."""
        response = (
            self.client.table("videos")
            .select("*")
            .eq("generation_date", generation_date.isoformat())
            .order("created_at", desc=True)
            .execute()
        )
        return response.data

    def get_scheduled_video_for_date(self, scheduled_date: date) -> Optional[Dict[str, Any]]:
        """Get the video scheduled for upload on a specific date."""
        response = (
            self.client.table("upload_schedule")
            .select("*, videos(*)")
            .eq("scheduled_date", scheduled_date.isoformat())
            .eq("status", "pending")
            .limit(1)
            .execute()
        )
        if response.data and len(response.data) > 0:
            return response.data[0].get("videos")
        return None

    def create_video(self, video_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new video record."""
        response = self.client.table("videos").insert(video_data).execute()
        return response.data[0]

    def update_video(self, video_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update a video record."""
        response = (
            self.client.table("videos")
            .update(updates)
            .eq("id", video_id)
            .execute()
        )
        return response.data[0] if response.data else None

    def delete_video(self, video_id: str) -> bool:
        """Delete a video record."""
        response = self.client.table("videos").delete().eq("id", video_id).execute()
        return len(response.data) > 0

    # ==========================================
    # UPLOAD SCHEDULE OPERATIONS
    # ==========================================

    def get_schedule_for_date(self, scheduled_date: date) -> Optional[Dict[str, Any]]:
        """Get the upload schedule for a specific date."""
        response = (
            self.client.table("upload_schedule")
            .select("*, videos(*)")
            .eq("scheduled_date", scheduled_date.isoformat())
            .limit(1)
            .execute()
        )
        return response.data[0] if response.data else None

    def create_schedule(self, schedule_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new upload schedule."""
        response = self.client.table("upload_schedule").insert(schedule_data).execute()
        return response.data[0]

    def update_schedule(self, schedule_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update an upload schedule."""
        response = (
            self.client.table("upload_schedule")
            .update(updates)
            .eq("id", schedule_id)
            .execute()
        )
        return response.data[0] if response.data else None

    def delete_schedule_for_date(self, scheduled_date: date) -> bool:
        """Delete the upload schedule for a specific date."""
        response = (
            self.client.table("upload_schedule")
            .delete()
            .eq("scheduled_date", scheduled_date.isoformat())
            .execute()
        )
        return len(response.data) > 0

    def get_pending_uploads(self) -> List[Dict[str, Any]]:
        """Get all pending uploads that are due."""
        now = datetime.utcnow().isoformat()
        response = (
            self.client.table("upload_schedule")
            .select("*, videos(*)")
            .eq("status", "pending")
            .lte("scheduled_time", now)
            .order("scheduled_time")
            .execute()
        )
        return response.data

    # ==========================================
    # SETTINGS OPERATIONS
    # ==========================================

    def get_setting(self, key: str) -> Optional[Any]:
        """Get a setting value by key."""
        response = (
            self.client.table("settings")
            .select("value")
            .eq("key", key)
            .limit(1)
            .execute()
        )
        if response.data and len(response.data) > 0:
            return response.data[0].get("value")
        return None

    def set_setting(self, key: str, value: Any, description: str = None) -> None:
        """Set a setting value (upsert)."""
        data = {"key": key, "value": value}
        if description:
            data["description"] = description

        self.client.table("settings").upsert(data).execute()

    def get_all_settings(self) -> Dict[str, Any]:
        """Get all settings as a dictionary."""
        response = self.client.table("settings").select("*").execute()
        return {row["key"]: row["value"] for row in response.data}

    # ==========================================
    # YOUTUBE TOKENS
    # ==========================================

    def get_youtube_tokens(self) -> Optional[Dict[str, Any]]:
        """Get stored YouTube OAuth tokens."""
        response = (
            self.client.table("youtube_tokens")
            .select("*")
            .limit(1)
            .execute()
        )
        return response.data[0] if response.data else None

    def save_youtube_tokens(self, tokens: Dict[str, Any]) -> None:
        """Save YouTube OAuth tokens (replaces existing)."""
        # Delete existing tokens
        self.client.table("youtube_tokens").delete().neq("id", "00000000-0000-0000-0000-000000000000").execute()
        # Insert new tokens
        self.client.table("youtube_tokens").insert(tokens).execute()

    def delete_youtube_tokens(self) -> None:
        """Delete all YouTube tokens."""
        self.client.table("youtube_tokens").delete().neq("id", "00000000-0000-0000-0000-000000000000").execute()

    # ==========================================
    # GENERATION LOG
    # ==========================================

    def log_generation(
        self,
        action: str,
        status: str,
        video_id: str = None,
        step_from: int = None,
        error_message: str = None,
        duration_seconds: float = None
    ) -> Dict[str, Any]:
        """Log a generation action."""
        data = {
            "action": action,
            "status": status,
        }
        if video_id:
            data["video_id"] = video_id
        if step_from:
            data["step_from"] = step_from
        if error_message:
            data["error_message"] = error_message
        if duration_seconds:
            data["duration_seconds"] = duration_seconds

        response = self.client.table("generation_log").insert(data).execute()
        return response.data[0]

    def get_recent_logs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent generation logs."""
        response = (
            self.client.table("generation_log")
            .select("*")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return response.data


# Global database instance (lazy loaded)
_db: Optional[Database] = None


def get_db() -> Database:
    """Get the global database instance."""
    global _db
    if _db is None:
        _db = Database()
    return _db
