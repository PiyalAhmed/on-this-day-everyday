"""
Pydantic Models
===============
Data models for API requests/responses and data validation.
"""

from datetime import date, datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class VideoStatus(str, Enum):
    """Possible video status values."""
    GENERATING = "generating"
    PENDING = "pending"
    SCHEDULED = "scheduled"
    REJECTED = "rejected"
    UPLOADED = "uploaded"
    FAILED = "failed"


class ScheduleStatus(str, Enum):
    """Possible upload schedule status values."""
    PENDING = "pending"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"


# ==========================================
# VIDEO MODELS
# ==========================================

class VideoBase(BaseModel):
    """Base video model with common fields."""
    title: str
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)


class VideoCreate(VideoBase):
    """Model for creating a new video record."""
    video_path: str
    metadata_path: Optional[str] = None
    generation_date: date
    status: VideoStatus = VideoStatus.PENDING
    duration_seconds: Optional[int] = None
    source_url: Optional[str] = None
    source_title: Optional[str] = None
    fact_checked: bool = False
    script_json: Optional[Dict[str, Any]] = None


class VideoUpdate(BaseModel):
    """Model for updating a video record."""
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    hashtags: Optional[List[str]] = None
    status: Optional[VideoStatus] = None
    scheduled_at: Optional[datetime] = None
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    rejected_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None


class Video(VideoBase):
    """Complete video model with all fields."""
    id: str
    video_path: str
    metadata_path: Optional[str] = None
    thumbnail_path: Optional[str] = None
    status: VideoStatus
    scheduled_at: Optional[datetime] = None
    uploaded_at: Optional[datetime] = None
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    generated_at: datetime
    generation_date: date
    script_json: Optional[Dict[str, Any]] = None
    rejected_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    regeneration_count: int = 0
    parent_video_id: Optional[str] = None
    duration_seconds: Optional[int] = None
    source_url: Optional[str] = None
    source_title: Optional[str] = None
    fact_checked: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class VideoListResponse(BaseModel):
    """Response model for video list endpoint."""
    videos: List[Video]
    total: int
    page: int
    per_page: int


# ==========================================
# SCHEDULE MODELS
# ==========================================

class ScheduleCreate(BaseModel):
    """Model for creating an upload schedule."""
    video_id: str
    scheduled_date: date
    scheduled_time: datetime


class ScheduleUpdate(BaseModel):
    """Model for updating an upload schedule."""
    scheduled_time: Optional[datetime] = None
    status: Optional[ScheduleStatus] = None


class Schedule(BaseModel):
    """Complete schedule model."""
    id: str
    video_id: str
    scheduled_date: date
    scheduled_time: datetime
    status: ScheduleStatus
    uploaded_at: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    video: Optional[Video] = None

    class Config:
        from_attributes = True


# ==========================================
# API REQUEST/RESPONSE MODELS
# ==========================================

class ApproveVideoRequest(BaseModel):
    """Request to approve and schedule a video."""
    scheduled_time: Optional[datetime] = None  # If not provided, random time is chosen


class RejectVideoRequest(BaseModel):
    """Request to reject a video."""
    reason: Optional[str] = None


class RescheduleVideoRequest(BaseModel):
    """Request to reschedule a video upload."""
    scheduled_time: datetime


class RegenerateVideoRequest(BaseModel):
    """Request to regenerate a video."""
    from_step: Optional[int] = None  # If None, full regeneration


class GenerateVideoRequest(BaseModel):
    """Request to manually trigger video generation."""
    generation_date: Optional[str] = None  # Format: "MM-DD" or None for today
    specific_event: Optional[str] = None


class StatusResponse(BaseModel):
    """System status response."""
    status: str
    youtube_connected: bool
    next_generation: Optional[datetime] = None
    scheduled_uploads_today: int
    pending_videos_today: int
    total_uploaded: int


class ActionResponse(BaseModel):
    """Generic action response."""
    success: bool
    message: str
    video: Optional[Video] = None


# ==========================================
# SETTINGS MODELS
# ==========================================

class UploadTimeRange(BaseModel):
    """Upload time window configuration."""
    start: str = "17:00"  # 5 PM
    end: str = "20:00"    # 8 PM


class Settings(BaseModel):
    """Application settings."""
    generation_time: str = "04:00"
    upload_time_range: UploadTimeRange = Field(default_factory=UploadTimeRange)
    timezone: str = "Asia/Kuala_Lumpur"
    youtube_connected: bool = False
    auto_schedule: bool = True


class SettingsUpdate(BaseModel):
    """Model for updating settings."""
    generation_time: Optional[str] = None
    upload_time_range: Optional[UploadTimeRange] = None
    auto_schedule: Optional[bool] = None


# ==========================================
# YOUTUBE MODELS
# ==========================================

class YouTubeAuthUrl(BaseModel):
    """Response with YouTube OAuth URL."""
    auth_url: str


class YouTubeConnectionStatus(BaseModel):
    """YouTube connection status."""
    connected: bool
    channel_name: Optional[str] = None
    channel_id: Optional[str] = None


# ==========================================
# GENERATION LOG MODELS
# ==========================================

class GenerationLog(BaseModel):
    """Generation log entry."""
    id: str
    video_id: Optional[str] = None
    action: str
    step_from: Optional[int] = None
    status: str
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ==========================================
# DASHBOARD VIEW MODELS
# ==========================================

class DashboardStats(BaseModel):
    """Statistics for the dashboard."""
    today: date
    total_videos: int
    uploaded_today: int
    pending_today: int
    scheduled_today: int
    rejected_today: int
    total_uploaded_all_time: int


class TodaySchedule(BaseModel):
    """Today's upload schedule info."""
    has_scheduled: bool
    scheduled_video: Optional[Video] = None
    scheduled_time: Optional[datetime] = None


class DashboardData(BaseModel):
    """Complete dashboard data."""
    stats: DashboardStats
    today_schedule: TodaySchedule
    recent_videos: List[Video]
    youtube_connected: bool
    next_generation_time: Optional[datetime] = None
