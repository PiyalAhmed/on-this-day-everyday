"""
API Routes
==========
REST API endpoints for video management, generation, and scheduling.
"""

import logging
from datetime import date, datetime
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel

from ..models import (
    Video,
    VideoStatus,
    ActionResponse,
    StatusResponse,
    ApproveVideoRequest,
    RejectVideoRequest,
    RescheduleVideoRequest,
    RegenerateVideoRequest,
    GenerateVideoRequest,
)
from ..services.video_manager import get_video_manager
from ..services.file_video_manager import get_file_video_manager
from ..services.generator import get_generator
from ..services.scheduler import get_scheduler
from ..services.youtube_uploader import get_youtube_uploader
from ..database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["api"])


# ==========================================
# VIDEO CRUD
# ==========================================

@router.get("/videos", response_model=List[dict])
async def list_videos(
    status: Optional[str] = Query(None, description="Filter by status"),
    generation_date: Optional[str] = Query(None, description="Filter by date (YYYY-MM-DD)"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List all videos with optional filtering (from output folder)."""
    file_video_manager = get_file_video_manager()

    # Get videos from output folder
    if generation_date:
        try:
            gen_date = date.fromisoformat(generation_date)
            videos = file_video_manager.get_videos_for_date(gen_date)
        except ValueError:
            raise HTTPException(400, "Invalid date format. Use YYYY-MM-DD")
    else:
        videos = file_video_manager.get_all_videos(limit=limit, offset=offset)

    # Filter by status if provided
    if status:
        try:
            VideoStatus(status)  # Validate status
            videos = [v for v in videos if v["status"] == status]
        except ValueError:
            raise HTTPException(400, f"Invalid status. Valid values: {[s.value for s in VideoStatus]}")

    return videos


@router.get("/videos/today", response_model=List[dict])
async def list_todays_videos():
    """Get all videos generated today (from output folder)."""
    file_video_manager = get_file_video_manager()
    return file_video_manager.get_todays_videos()


@router.get("/videos/{video_id}", response_model=dict)
async def get_video(video_id: str):
    """Get a single video by ID (from output folder)."""
    file_video_manager = get_file_video_manager()
    video = file_video_manager.get_video(video_id)

    if not video:
        raise HTTPException(404, "Video not found")

    return video


@router.delete("/videos/{video_id}", response_model=ActionResponse)
async def delete_video(video_id: str, delete_file: bool = Query(False)):
    """
    Delete a video record.
    Cannot delete scheduled videos - reject them first.
    """
    video_manager = get_video_manager()

    try:
        video = video_manager.get_video(video_id)
        if not video:
            raise HTTPException(404, "Video not found")

        if delete_file:
            video_manager.delete_video_file(video_id)

        video_manager.delete_video(video_id)

        return ActionResponse(
            success=True,
            message=f"Video '{video['title']}' deleted",
        )

    except ValueError as e:
        raise HTTPException(400, str(e))


# ==========================================
# VIDEO ACTIONS
# ==========================================

@router.post("/videos/{video_id}/approve", response_model=ActionResponse)
async def approve_video(video_id: str, request: ApproveVideoRequest = None):
    """
    Approve a video and schedule it for upload.
    Only one video can be scheduled per day.
    """
    video_manager = get_video_manager()
    file_video_manager = get_file_video_manager()

    try:
        scheduled_time = request.scheduled_time if request else None
        video = video_manager.approve_video(video_id, scheduled_time)

        # Also update the JSON file
        file_video_manager.mark_as_scheduled(video_id, datetime.fromisoformat(video['scheduled_at']))

        return ActionResponse(
            success=True,
            message=f"Video scheduled for {video['scheduled_at']}",
            video=video,
        )

    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/videos/{video_id}/upload-now")
async def upload_video_now(video_id: str):
    """Upload a video to YouTube immediately (bypass scheduling)."""
    from ..services.youtube_uploader import get_youtube_uploader
    file_video_manager = get_file_video_manager()

    try:
        # Get the video from file manager
        video = file_video_manager.get_video(video_id)
        if not video:
            raise HTTPException(404, "Video not found")

        if video.get("status") == "uploaded":
            raise HTTPException(400, "Video already uploaded")

        # Upload using the uploader service
        uploader = get_youtube_uploader()
        result = await uploader.upload_video(video_id)

        return {
            "success": True,
            "message": "Video uploaded successfully!",
            "youtube_url": result["youtube_url"],
            "youtube_id": result["youtube_video_id"],
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Upload failed: {str(e)}")


@router.post("/videos/{video_id}/reject", response_model=ActionResponse)
async def reject_video(video_id: str, request: RejectVideoRequest = None):
    """Reject a video."""
    video_manager = get_video_manager()
    file_video_manager = get_file_video_manager()

    try:
        reason = request.reason if request else None
        video = video_manager.reject_video(video_id, reason)

        # Also update the JSON file
        file_video_manager.mark_as_rejected(video_id, reason)

        return ActionResponse(
            success=True,
            message="Video rejected",
            video=video,
        )

    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/videos/{video_id}/reschedule", response_model=ActionResponse)
async def reschedule_video(video_id: str, request: RescheduleVideoRequest):
    """Reschedule a video's upload time."""
    video_manager = get_video_manager()
    file_video_manager = get_file_video_manager()

    try:
        video = video_manager.reschedule_video(video_id, request.scheduled_time)

        # Also update the JSON file
        file_video_manager.mark_as_scheduled(video_id, request.scheduled_time)

        return ActionResponse(
            success=True,
            message=f"Video rescheduled to {video['scheduled_at']}",
            video=video,
        )

    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/videos/{video_id}/regenerate", response_model=ActionResponse)
async def regenerate_video(
    video_id: str,
    request: RegenerateVideoRequest = None,
    background_tasks: BackgroundTasks = None,
):
    """
    Regenerate a video.
    If from_step is provided, regenerates from that step using existing assets.
    Otherwise, performs a full regeneration.
    """
    generator = get_generator()

    try:
        from_step = request.from_step if request else None
        new_video_id = generator.regenerate_video(video_id, from_step=from_step)

        step_msg = f"from step {from_step}" if from_step else "from scratch"

        return ActionResponse(
            success=True,
            message=f"Regeneration started {step_msg}. New video ID: {new_video_id}",
            video={"id": new_video_id, "status": "generating"},
        )

    except ValueError as e:
        raise HTTPException(400, str(e))


# ==========================================
# GENERATION
# ==========================================

@router.post("/generate")
async def generate_video(request: GenerateVideoRequest = None):
    """Manually trigger video generation."""
    generator = get_generator()

    # Parse generation_date string to date object if provided
    gen_date = None
    if request and request.generation_date:
        from datetime import datetime
        # Format is "MM-DD"
        try:
            month, day = request.generation_date.split('-')
            current_year = datetime.now().year
            gen_date = datetime(current_year, int(month), int(day)).date()
        except (ValueError, IndexError) as e:
            raise HTTPException(status_code=400, detail=f"Invalid date format. Expected MM-DD, got: {request.generation_date}")

    specific_event = request.specific_event if request else None

    video_id = generator.generate_video(
        generation_date=gen_date,
        specific_event=specific_event,
    )

    return {
        "success": True,
        "message": "Video generation started in background",
        "video_id": video_id,
    }


@router.get("/pipeline-steps")
async def get_pipeline_steps():
    """Get the list of pipeline steps for partial regeneration."""
    generator = get_generator()
    return generator.get_pipeline_steps()


@router.get("/generation-logs")
async def get_generation_logs(limit: int = Query(20, ge=1, le=100)):
    """Get recent generation logs."""
    generator = get_generator()
    return generator.get_recent_logs(limit=limit)


@router.get("/generation-status")
async def get_generation_status():
    """Check if a video is currently being generated."""
    generator = get_generator()
    return generator.get_generation_status()


@router.post("/cancel-generation")
async def cancel_generation():
    """Cancel the current video generation."""
    generator = get_generator()
    return generator.cancel_generation()


# ==========================================
# SCHEDULING
# ==========================================

@router.get("/schedule/today")
async def get_todays_schedule():
    """Get today's upload schedule."""
    file_video_manager = get_file_video_manager()
    scheduled = file_video_manager.get_todays_scheduled_video()

    if scheduled:
        return {
            "has_scheduled": True,
            "video": scheduled,
        }

    return {
        "has_scheduled": False,
        "video": None,
    }


@router.get("/schedule/pending")
async def get_pending_uploads():
    """Get all pending uploads that are due."""
    # This still uses database for schedule tracking
    video_manager = get_video_manager()
    return video_manager.get_pending_uploads()


# ==========================================
# STATUS
# ==========================================

@router.get("/status", response_model=StatusResponse)
async def get_system_status():
    """Get overall system status."""
    file_video_manager = get_file_video_manager()
    scheduler = get_scheduler()
    youtube = get_youtube_uploader()

    stats = file_video_manager.get_stats()
    next_gen = scheduler.get_next_generation_time()

    return StatusResponse(
        status="running",
        youtube_connected=youtube.is_connected(),
        next_generation=next_gen,
        scheduled_uploads_today=stats["scheduled_today"],
        pending_videos_today=stats["pending_today"],
        total_uploaded=stats["total_uploaded_all_time"],
    )


@router.get("/stats")
async def get_stats():
    """Get video statistics (from output folder)."""
    file_video_manager = get_file_video_manager()
    return file_video_manager.get_stats()


@router.get("/scheduler/jobs")
async def get_scheduler_jobs():
    """Get all scheduled jobs."""
    scheduler = get_scheduler()
    return scheduler.get_jobs()


# ==========================================
# SYNC
# ==========================================

@router.post("/sync", response_model=ActionResponse)
async def sync_videos():
    """
    Sync videos from the output folder to the database.
    Useful for importing existing videos.
    """
    video_manager = get_video_manager()
    count = video_manager.sync_from_output_folder()

    return ActionResponse(
        success=True,
        message=f"Synced {count} new videos from output folder",
    )


# ==========================================
# SETTINGS
# ==========================================

@router.get("/settings")
async def get_settings():
    """Get all application settings."""
    db = get_db()
    return db.get_all_settings()


@router.put("/settings/{key}")
async def update_setting(key: str, value: dict):
    """Update a specific setting."""
    db = get_db()

    # Validate key
    valid_keys = ["generation_time", "upload_time_range", "auto_schedule"]
    if key not in valid_keys:
        raise HTTPException(400, f"Invalid setting key. Valid keys: {valid_keys}")

    db.set_setting(key, value.get("value"))

    # If generation_time changed, update scheduler
    if key == "generation_time":
        scheduler = get_scheduler()
        time_str = value.get("value", "04:00")
        hour, minute = map(int, time_str.split(":"))
        scheduler.update_generation_time(hour, minute)

    return {"success": True, "key": key, "value": value.get("value")}
