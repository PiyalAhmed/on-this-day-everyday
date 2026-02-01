"""
Dashboard Routes
================
HTML routes for the web dashboard using Jinja2 templates.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates
import pytz

from ..config import get_config
from ..services.file_video_manager import get_file_video_manager
from ..services.scheduler import get_scheduler
from ..services.youtube_uploader import get_youtube_uploader
from ..services.generator import get_generator

logger = logging.getLogger(__name__)

router = APIRouter(tags=["dashboard"])

# Setup templates
config = get_config()
templates = Jinja2Templates(directory=str(config.templates_dir))


# ==========================================
# TEMPLATE HELPERS
# ==========================================

def get_common_context(request: Request) -> dict:
    """Get common context for all templates."""
    file_video_manager = get_file_video_manager()
    scheduler = get_scheduler()
    youtube = get_youtube_uploader()

    tz = pytz.timezone(config.scheduler.timezone)
    now = datetime.now(tz)

    return {
        "request": request,
        "now": now,
        "today": now.date(),
        "youtube_connected": youtube.is_connected(),
        "next_generation": scheduler.get_next_generation_time(),
        "stats": file_video_manager.get_stats(),
    }


# ==========================================
# DASHBOARD PAGES
# ==========================================

@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard page."""
    file_video_manager = get_file_video_manager()
    generator = get_generator()

    context = get_common_context(request)

    # Get today's videos from output folder (local files only)
    today_videos = file_video_manager.get_todays_videos()

    # Get today's scheduled video
    scheduled_video = file_video_manager.get_todays_scheduled_video()

    # Get recent videos (all time, limit 20) from output folder
    recent_videos = file_video_manager.get_all_videos(limit=20)

    # Get current generation status
    generation_status = generator.get_generation_status()

    context.update({
        "today_videos": today_videos,
        "scheduled_video": scheduled_video,
        "recent_videos": recent_videos,
        "generation_status": generation_status,
    })

    return templates.TemplateResponse("dashboard.html", context)


@router.get("/video/{video_id}", response_class=HTMLResponse)
async def video_detail(request: Request, video_id: str):
    """Video detail page."""
    from utils import load_config, has_temp_resources

    file_video_manager = get_file_video_manager()
    generator = get_generator()

    video = file_video_manager.get_video(video_id)
    if not video:
        raise HTTPException(404, "Video not found")

    # Check if temp resources exist for this video
    # For now, check if temp folder has any files (since we clean on generation start)
    config_obj = load_config()
    temp_folder_has_files = config_obj.paths.temp.exists() and any(config_obj.paths.temp.iterdir())

    context = get_common_context(request)
    context.update({
        "video": video,
        "pipeline_steps": generator.get_pipeline_steps(),
        "has_temp_resources": temp_folder_has_files,
    })

    return templates.TemplateResponse("video_detail.html", context)


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """Settings page."""
    from ..database import get_db

    db = get_db()
    youtube = get_youtube_uploader()

    context = get_common_context(request)
    context.update({
        "settings": db.get_all_settings(),
        "youtube_status": youtube.get_connection_status(),
        "youtube_configured": config.youtube.is_configured,
    })

    return templates.TemplateResponse("settings.html", context)


@router.get("/logs", response_class=HTMLResponse)
async def logs_page(request: Request):
    """Generation logs page."""
    generator = get_generator()

    context = get_common_context(request)
    context.update({
        "logs": generator.get_recent_logs(limit=50),
    })

    return templates.TemplateResponse("logs.html", context)


# ==========================================
# VIDEO FILE SERVING
# ==========================================

@router.get("/videos/{date_folder:path}/{filename}")
async def serve_video(date_folder: str, filename: str):
    """Serve video files from the output directory."""
    # URL decode the date folder (handles %20 for spaces)
    from urllib.parse import unquote
    date_folder = unquote(date_folder)
    filename = unquote(filename)

    video_path = config.output_dir / date_folder / filename

    if not video_path.exists():
        raise HTTPException(404, f"Video file not found: {video_path}")

    # Security check - ensure path is within output directory
    try:
        video_path.resolve().relative_to(config.output_dir.resolve())
    except ValueError:
        raise HTTPException(403, "Access denied")

    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=filename,
    )


@router.get("/thumbnails/{video_id}")
async def serve_thumbnail(video_id: str):
    """
    Serve video thumbnail.
    If no thumbnail exists, returns a placeholder.
    """
    file_video_manager = get_file_video_manager()
    video = file_video_manager.get_video(video_id)

    if not video:
        raise HTTPException(404, "Video not found")

    # Check for thumbnail
    if video.get("thumbnail_path"):
        thumb_path = Path(video["thumbnail_path"])
        if thumb_path.exists():
            return FileResponse(str(thumb_path), media_type="image/jpeg")

    # Return placeholder
    placeholder = config.static_dir / "img" / "placeholder.jpg"
    if placeholder.exists():
        return FileResponse(str(placeholder), media_type="image/jpeg")

    raise HTTPException(404, "Thumbnail not found")
