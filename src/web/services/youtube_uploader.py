"""
YouTube Uploader Service
========================
Handles YouTube OAuth authentication and video uploads using the
YouTube Data API v3.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

from ..config import get_config
from ..database import get_db, Database
from .video_manager import get_video_manager
from .file_video_manager import get_file_video_manager

logger = logging.getLogger(__name__)

# YouTube API scopes
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


class YouTubeUploader:
    """
    Service for uploading videos to YouTube using OAuth 2.0.

    Handles:
    - OAuth flow initiation and callback
    - Token storage and refresh
    - Video uploads with metadata
    - Connection status checks
    """

    def __init__(self, db: Database = None):
        self.db = db or get_db()
        self.config = get_config()
        self._youtube_service = None

    # ==========================================
    # OAUTH FLOW
    # ==========================================

    def get_auth_url(self) -> str:
        """
        Get the OAuth authorization URL.
        User should be redirected to this URL to authorize.
        """
        if not self.config.youtube.is_configured:
            raise ValueError(
                "YouTube OAuth not configured. "
                "Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET."
            )

        flow = Flow.from_client_config(
            client_config={
                "web": {
                    "client_id": self.config.youtube.client_id,
                    "client_secret": self.config.youtube.client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [self.config.youtube.redirect_uri],
                }
            },
            scopes=YOUTUBE_SCOPES,
        )
        flow.redirect_uri = self.config.youtube.redirect_uri

        auth_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",  # Force consent to get refresh token
        )

        return auth_url

    def handle_callback(self, authorization_response: str) -> Dict[str, Any]:
        """
        Handle the OAuth callback and save tokens.

        Args:
            authorization_response: The full callback URL with auth code

        Returns:
            Dict with connection status and channel info
        """
        if not self.config.youtube.is_configured:
            raise ValueError("YouTube OAuth not configured")

        flow = Flow.from_client_config(
            client_config={
                "web": {
                    "client_id": self.config.youtube.client_id,
                    "client_secret": self.config.youtube.client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [self.config.youtube.redirect_uri],
                }
            },
            scopes=YOUTUBE_SCOPES,
        )
        flow.redirect_uri = self.config.youtube.redirect_uri

        # Exchange authorization code for tokens
        flow.fetch_token(authorization_response=authorization_response)
        credentials = flow.credentials

        # Get channel info first
        channel_info = self._get_channel_info(credentials)

        # Save tokens to database with channel info included
        token_data = {
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "token_uri": credentials.token_uri,
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "scopes": list(credentials.scopes) if credentials.scopes else YOUTUBE_SCOPES,
            "expiry": credentials.expiry.isoformat() if credentials.expiry else None,
            "channel_name": channel_info.get("channel_name"),
            "channel_id": channel_info.get("channel_id"),
        }
        self.db.save_youtube_tokens(token_data)

        # Update settings
        self.db.set_setting("youtube_connected", True)

        logger.info(f"YouTube connected: {channel_info.get('channel_name', 'Unknown')}")

        return {
            "connected": True,
            **channel_info,
        }

    def disconnect(self):
        """Disconnect YouTube (revoke tokens)."""
        self.db.delete_youtube_tokens()
        self.db.set_setting("youtube_connected", False)
        self._youtube_service = None
        logger.info("YouTube disconnected")

    # ==========================================
    # CONNECTION STATUS
    # ==========================================

    def is_connected(self) -> bool:
        """Check if YouTube is connected with valid tokens."""
        tokens = self.db.get_youtube_tokens()
        if not tokens:
            return False

        # Try to build credentials and check validity
        try:
            credentials = self._get_credentials()
            return credentials is not None and credentials.valid
        except Exception:
            return False

    def get_connection_status(self) -> Dict[str, Any]:
        """Get detailed connection status."""
        tokens = self.db.get_youtube_tokens()
        if not tokens:
            return {
                "connected": False,
                "channel_name": None,
                "channel_id": None,
            }

        # First check if we have cached channel info in the tokens
        if tokens.get("channel_name") and tokens.get("channel_id"):
            return {
                "connected": True,
                "channel_name": tokens["channel_name"],
                "channel_id": tokens["channel_id"],
            }

        try:
            credentials = self._get_credentials()
            if credentials:
                channel_info = self._get_channel_info(credentials)

                # Cache the channel info in the tokens if we got it
                if channel_info.get("channel_name"):
                    tokens_update = {
                        **tokens,
                        "channel_name": channel_info["channel_name"],
                        "channel_id": channel_info["channel_id"],
                    }
                    self.db.save_youtube_tokens(tokens_update)

                return {
                    "connected": True,
                    **channel_info,
                }
        except Exception as e:
            logger.error(f"Error checking connection: {e}")

        # If we have tokens but couldn't get channel info, still show as connected
        return {
            "connected": True,
            "channel_name": None,
            "channel_id": None,
        }

    def refresh_channel_info(self) -> Dict[str, Any]:
        """Force refresh channel info from YouTube API."""
        tokens = self.db.get_youtube_tokens()
        if not tokens:
            raise ValueError("YouTube not connected")

        credentials = self._get_credentials()
        if not credentials:
            raise ValueError("Invalid credentials")

        channel_info = self._get_channel_info(credentials)

        # Update the stored tokens with channel info
        if channel_info.get("channel_name"):
            tokens_update = {
                **tokens,
                "channel_name": channel_info["channel_name"],
                "channel_id": channel_info["channel_id"],
            }
            self.db.save_youtube_tokens(tokens_update)

        return {
            "connected": True,
            **channel_info,
        }

    def _get_credentials(self) -> Optional[Credentials]:
        """Get OAuth credentials from stored tokens."""
        tokens = self.db.get_youtube_tokens()
        if not tokens:
            return None

        credentials = Credentials(
            token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_uri=tokens["token_uri"],
            client_id=tokens["client_id"],
            client_secret=tokens["client_secret"],
            scopes=tokens["scopes"],
        )

        # Refresh if expired
        if credentials.expired and credentials.refresh_token:
            from google.auth.transport.requests import Request
            credentials.refresh(Request())

            # Save updated tokens
            self.db.save_youtube_tokens({
                "access_token": credentials.token,
                "refresh_token": credentials.refresh_token,
                "token_uri": credentials.token_uri,
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
                "scopes": list(credentials.scopes),
                "expiry": credentials.expiry.isoformat() if credentials.expiry else None,
            })

        return credentials

    def _get_channel_info(self, credentials: Credentials) -> Dict[str, Any]:
        """Get the authenticated user's channel info."""
        try:
            youtube = build("youtube", "v3", credentials=credentials)
            response = youtube.channels().list(
                part="snippet",
                mine=True,
            ).execute()

            if response.get("items"):
                channel = response["items"][0]
                return {
                    "channel_name": channel["snippet"]["title"],
                    "channel_id": channel["id"],
                }
        except Exception as e:
            logger.error(f"Error getting channel info: {e}")

        return {
            "channel_name": None,
            "channel_id": None,
        }

    # ==========================================
    # VIDEO UPLOAD
    # ==========================================

    async def upload_video(self, video_id: str) -> Dict[str, Any]:
        """
        Upload a video to YouTube.

        Args:
            video_id: The video ID to upload

        Returns:
            Dict with youtube_video_id and youtube_url
        """
        # Use file-based data as primary source
        file_video_manager = get_file_video_manager()
        video = file_video_manager.get_video(video_id)

        if not video:
            raise ValueError("Video not found")

        video_path = Path(video["video_path"])
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        credentials = self._get_credentials()
        if not credentials:
            raise ValueError("YouTube not connected")

        youtube = build("youtube", "v3", credentials=credentials)

        # Prepare video metadata
        body = {
            "snippet": {
                "title": video["title"],
                "description": video.get("description", ""),
                "tags": video.get("tags", []),
                "categoryId": "27",  # Education
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
                "shorts": True,  # Mark as Shorts
            },
        }

        # Create media upload
        media = MediaFileUpload(
            str(video_path),
            mimetype="video/mp4",
            resumable=True,
        )

        try:
            logger.info(f"Starting upload: {video['title']}")

            # Execute upload
            request = youtube.videos().insert(
                part=",".join(body.keys()),
                body=body,
                media_body=media,
            )

            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    logger.info(f"Upload progress: {int(status.progress() * 100)}%")

            youtube_video_id = response["id"]
            youtube_url = f"https://www.youtube.com/shorts/{youtube_video_id}"

            logger.info(f"Upload complete: {youtube_url}")

            # Update the JSON file (primary source)
            file_video_manager.mark_as_uploaded(
                video_id,
                youtube_video_id=youtube_video_id,
                youtube_url=youtube_url,
            )

            # Also update database if video exists there
            video_manager = get_video_manager()
            db_video = video_manager.get_video(video_id)
            if db_video:
                video_manager.mark_as_uploaded(
                    video_id,
                    youtube_video_id=youtube_video_id,
                    youtube_url=youtube_url,
                )

            # Clean up temporary files after successful upload
            # This will work best once temp files are organized with video ID prefixes
            try:
                from utils import load_config, clean_video_temp_files
                config = load_config()

                # Extract date from video metadata if available
                date_str = video.get("date_folder")  # e.g., "27 Dec 2025"

                # Clean temp files for this video
                # Note: Currently temp files don't have video ID prefixes,
                # so this will be more effective once the temp folder is fully refactored
                clean_video_temp_files(config, video_id, date_str)
                logger.info(f"Cleaned temporary files for video {video_id}")
            except Exception as e:
                logger.warning(f"Failed to clean temp files: {e}")

            return {
                "youtube_video_id": youtube_video_id,
                "youtube_url": youtube_url,
            }

        except HttpError as e:
            error_content = json.loads(e.content.decode())
            error_msg = error_content.get("error", {}).get("message", str(e))
            logger.error(f"YouTube API error: {error_msg}")

            # Update file (primary source)
            file_video_manager.mark_as_failed(video_id, error_msg)

            # Also update database if video exists there
            video_manager = get_video_manager()
            db_video = video_manager.get_video(video_id)
            if db_video:
                video_manager.mark_as_failed(video_id, error_msg)

            raise ValueError(f"YouTube upload failed: {error_msg}")

        except Exception as e:
            logger.error(f"Upload error: {e}")

            # Update file (primary source)
            file_video_manager.mark_as_failed(video_id, str(e))

            # Also update database if video exists there
            video_manager = get_video_manager()
            db_video = video_manager.get_video(video_id)
            if db_video:
                video_manager.mark_as_failed(video_id, str(e))

            raise


# Global instance (lazy loaded)
_uploader: Optional[YouTubeUploader] = None


def get_youtube_uploader() -> YouTubeUploader:
    """Get the global YouTube uploader instance."""
    global _uploader
    if _uploader is None:
        _uploader = YouTubeUploader()
    return _uploader
