"""
YouTube OAuth Routes
====================
Handles YouTube OAuth flow for authentication and authorization.
"""

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse

from ..config import get_config
from ..services.youtube_uploader import get_youtube_uploader

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/youtube", tags=["youtube"])


@router.get("/auth")
async def youtube_auth():
    """
    Initiate YouTube OAuth flow.
    Redirects user to Google's consent screen.
    """
    uploader = get_youtube_uploader()

    try:
        auth_url = uploader.get_auth_url()
        return RedirectResponse(url=auth_url)

    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/callback")
async def youtube_callback(request: Request):
    """
    Handle OAuth callback from Google.
    Saves tokens and redirects to settings page.
    """
    uploader = get_youtube_uploader()

    # Get the full URL for token exchange
    authorization_response = str(request.url)

    # Check for error
    error = request.query_params.get("error")
    if error:
        logger.error(f"YouTube OAuth error: {error}")
        return RedirectResponse(
            url=f"/settings?error={error}",
            status_code=303,
        )

    try:
        result = uploader.handle_callback(authorization_response)

        channel_name = result.get("channel_name", "Unknown")
        return RedirectResponse(
            url=f"/settings?youtube_connected=true&channel={channel_name}",
            status_code=303,
        )

    except Exception as e:
        logger.error(f"YouTube callback error: {e}")
        return RedirectResponse(
            url=f"/settings?error={str(e)}",
            status_code=303,
        )


@router.post("/disconnect")
async def youtube_disconnect():
    """Disconnect YouTube account."""
    uploader = get_youtube_uploader()
    uploader.disconnect()

    return {"success": True, "message": "YouTube disconnected"}


@router.get("/status")
async def youtube_status():
    """Get YouTube connection status."""
    uploader = get_youtube_uploader()
    return uploader.get_connection_status()


@router.post("/refresh")
async def youtube_refresh():
    """Refresh YouTube channel info from API."""
    uploader = get_youtube_uploader()

    if not uploader.is_connected():
        raise HTTPException(400, "YouTube not connected")

    try:
        # Force refresh by clearing cached channel info and fetching again
        status = uploader.refresh_channel_info()
        return {
            "success": True,
            "message": "Channel info refreshed",
            **status,
        }
    except Exception as e:
        raise HTTPException(500, f"Failed to refresh: {str(e)}")


@router.post("/upload/{video_id}")
async def manual_upload(video_id: str):
    """
    Manually trigger upload for a video.
    Useful for testing or retrying failed uploads.
    """
    uploader = get_youtube_uploader()

    if not uploader.is_connected():
        raise HTTPException(400, "YouTube not connected")

    try:
        result = await uploader.upload_video(video_id)
        return {
            "success": True,
            "message": "Upload complete",
            **result,
        }

    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))
