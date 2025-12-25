"""
Web Application Configuration
=============================
Loads configuration from environment variables for Supabase, YouTube API,
and application settings.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Load .env file
load_dotenv()


@dataclass
class SupabaseConfig:
    """Supabase database configuration."""
    url: str
    key: str  # anon or service_role key

    @classmethod
    def from_env(cls) -> "SupabaseConfig":
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_KEY")

        if not url or not key:
            raise ValueError(
                "Missing Supabase configuration. "
                "Set SUPABASE_URL and SUPABASE_KEY environment variables."
            )

        return cls(url=url, key=key)


@dataclass
class YouTubeConfig:
    """YouTube OAuth configuration."""
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    redirect_uri: str = "http://localhost:8000/youtube/callback"

    # OAuth scopes required for uploading
    scopes: list = field(default_factory=lambda: [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.readonly",
    ])

    @classmethod
    def from_env(cls) -> "YouTubeConfig":
        return cls(
            client_id=os.getenv("YOUTUBE_CLIENT_ID"),
            client_secret=os.getenv("YOUTUBE_CLIENT_SECRET"),
            redirect_uri=os.getenv("YOUTUBE_REDIRECT_URI", "http://localhost:8000/youtube/callback"),
        )

    @property
    def is_configured(self) -> bool:
        """Check if YouTube OAuth is properly configured."""
        return bool(self.client_id and self.client_secret)


@dataclass
class SchedulerConfig:
    """Scheduler configuration for auto-generation and uploads."""
    # Default timezone for Malaysia
    timezone: str = "Asia/Kuala_Lumpur"

    # Daily generation time (24h format)
    generation_hour: int = 4
    generation_minute: int = 0

    # Upload time window (24h format) - YouTube Shorts optimal times
    upload_start_hour: int = 17  # 5 PM
    upload_start_minute: int = 0
    upload_end_hour: int = 20    # 8 PM
    upload_end_minute: int = 0


@dataclass
class WebConfig:
    """Complete web application configuration."""
    supabase: SupabaseConfig
    youtube: YouTubeConfig
    scheduler: SchedulerConfig

    # Server settings
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # Paths
    project_root: Path = field(default_factory=lambda: Path(__file__).parent.parent.parent)
    output_dir: Path = field(default_factory=lambda: Path(__file__).parent.parent.parent / "output")
    temp_dir: Path = field(default_factory=lambda: Path(__file__).parent.parent.parent / "temp")
    static_dir: Path = field(default_factory=lambda: Path(__file__).parent.parent / "static")
    templates_dir: Path = field(default_factory=lambda: Path(__file__).parent / "templates")

    @classmethod
    def from_env(cls) -> "WebConfig":
        """Load configuration from environment variables."""
        return cls(
            supabase=SupabaseConfig.from_env(),
            youtube=YouTubeConfig.from_env(),
            scheduler=SchedulerConfig(),
            host=os.getenv("WEB_HOST", "0.0.0.0"),
            port=int(os.getenv("WEB_PORT", "8000")),
            debug=os.getenv("WEB_DEBUG", "false").lower() == "true",
        )


# Global config instance (lazy loaded)
_config: Optional[WebConfig] = None


def get_config() -> WebConfig:
    """Get the global configuration instance."""
    global _config
    if _config is None:
        _config = WebConfig.from_env()
    return _config
