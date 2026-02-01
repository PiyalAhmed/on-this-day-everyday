"""
Chronos Utilities Module
========================
Configuration loading, logging setup, and file management utilities.
"""

import os
import re
import shutil
import logging
from pathlib import Path
from datetime import datetime
from typing import Any, Optional
from dataclasses import dataclass, field

import yaml
from dotenv import load_dotenv
from rich.logging import RichHandler
from rich.console import Console

# Global console for rich output
console = Console()

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent.resolve()

# Load environment variables from .env file if present
load_dotenv(PROJECT_ROOT / ".env")


@dataclass
class APIConfig:
    """API configuration settings."""
    provider: str  # "openai" or "gemini"
    # OpenAI
    openai_api_key: str
    openai_model: str
    dalle_model: str
    dalle_size: str
    dalle_quality: str
    # Gemini
    gemini_api_key: str
    gemini_model: str
    imagen_model: str
    # ElevenLabs
    elevenlabs_api_key: str
    elevenlabs_voice_id: str
    elevenlabs_model_id: str
    elevenlabs_stability: float
    elevenlabs_similarity_boost: float


@dataclass
class AudioConfig:
    """Audio processing configuration."""
    musicgen_model: str
    musicgen_duration_buffer: int  # Extra seconds to add to voice duration
    musicgen_guidance_scale: float
    musicgen_max_retries: int
    voice_level: float
    sfx_level: float
    bgm_level: float
    target_lufs: int
    sample_rate: int


@dataclass
class VisualConfig:
    """Visual processing configuration."""
    zoom_start: float
    zoom_end: float
    brightness: float
    contrast: int
    contrast_midpoint: int


@dataclass
class VideoConfig:
    """Video output configuration."""
    width: int
    height: int
    fps: int
    codec: str
    audio_codec: str
    audio_bitrate: str
    film_grain_opacity: float
    vignette_opacity: float


@dataclass
class CaptionConfig:
    """Caption rendering configuration."""
    font: str
    font_size: int
    highlight_color: str
    text_color: str
    stroke_color: str
    stroke_width: int
    position: str
    margin_bottom: int


@dataclass
class PathConfig:
    """File path configuration."""
    assets: Path
    sfx: Path
    overlays: Path
    fonts: Path
    output: Path
    temp: Path


@dataclass
class ContentConfig:
    """Content generation configuration."""
    niche: str
    style: str
    max_duration: int
    forbidden_intros: list[str]


@dataclass
class Config:
    """Main configuration container."""
    api: APIConfig
    audio: AudioConfig
    visual: VisualConfig
    video: VideoConfig
    captions: CaptionConfig
    paths: PathConfig
    content: ContentConfig


def _resolve_env_vars(value: str) -> str:
    """Resolve environment variable references in config values."""
    if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
        env_var = value[2:-1]
        env_value = os.environ.get(env_var)
        if env_value is None:
            raise ValueError(f"Environment variable {env_var} is not set")
        return env_value
    return value


def load_config(config_path: Optional[Path] = None) -> Config:
    """
    Load and validate configuration from YAML file.

    Args:
        config_path: Path to config file. Defaults to PROJECT_ROOT/config.yaml

    Returns:
        Config dataclass with all settings

    Raises:
        FileNotFoundError: If config file doesn't exist
        ValueError: If required settings are missing or invalid
    """
    if config_path is None:
        config_path = PROJECT_ROOT / "config.yaml"

    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path, 'r') as f:
        raw_config = yaml.safe_load(f)

    # Build API config with environment variable resolution
    api_section = raw_config['api']
    api_config = APIConfig(
        provider=api_section.get('provider', 'gemini'),
        # OpenAI
        openai_api_key=_resolve_env_vars(api_section['openai']['api_key']),
        openai_model=api_section['openai']['model'],
        dalle_model=api_section['openai']['dalle_model'],
        dalle_size=api_section['openai']['dalle_size'],
        dalle_quality=api_section['openai']['dalle_quality'],
        # Gemini
        gemini_api_key=_resolve_env_vars(api_section['gemini']['api_key']),
        gemini_model=api_section['gemini']['model'],
        imagen_model=api_section['gemini']['imagen_model'],
        # ElevenLabs
        elevenlabs_api_key=_resolve_env_vars(api_section['elevenlabs']['api_key']),
        elevenlabs_voice_id=api_section['elevenlabs']['voice_id'],
        elevenlabs_model_id=api_section['elevenlabs']['model_id'],
        elevenlabs_stability=api_section['elevenlabs']['stability'],
        elevenlabs_similarity_boost=api_section['elevenlabs']['similarity_boost'],
    )

    # Build audio config
    audio_section = raw_config['audio']
    audio_config = AudioConfig(
        musicgen_model=audio_section['musicgen']['model'],
        musicgen_duration_buffer=audio_section['musicgen']['duration_buffer'],
        musicgen_guidance_scale=audio_section['musicgen']['guidance_scale'],
        musicgen_max_retries=audio_section['musicgen']['max_retries'],
        voice_level=audio_section['levels']['voice'],
        sfx_level=audio_section['levels']['sfx'],
        bgm_level=audio_section['levels']['bgm'],
        target_lufs=audio_section['mastering']['target_lufs'],
        sample_rate=audio_section['mastering']['sample_rate'],
    )

    # Build visual config
    visual_section = raw_config['visual']
    visual_config = VisualConfig(
        zoom_start=visual_section['ken_burns']['zoom_start'],
        zoom_end=visual_section['ken_burns']['zoom_end'],
        brightness=visual_section['color']['brightness'],
        contrast=visual_section['color']['contrast'],
        contrast_midpoint=visual_section['color']['contrast_midpoint'],
    )

    # Build video config
    video_section = raw_config['video']
    video_config = VideoConfig(
        width=video_section['resolution']['width'],
        height=video_section['resolution']['height'],
        fps=video_section['fps'],
        codec=video_section['codec'],
        audio_codec=video_section['audio_codec'],
        audio_bitrate=video_section['audio_bitrate'],
        film_grain_opacity=video_section['overlays']['film_grain_opacity'],
        vignette_opacity=video_section['overlays']['vignette_opacity'],
    )

    # Build caption config
    caption_section = raw_config['captions']
    caption_config = CaptionConfig(
        font=caption_section['font'],
        font_size=caption_section['font_size'],
        highlight_color=caption_section['highlight_color'],
        text_color=caption_section['text_color'],
        stroke_color=caption_section['stroke_color'],
        stroke_width=caption_section['stroke_width'],
        position=caption_section['position'],
        margin_bottom=caption_section['margin_bottom'],
    )

    # Build path config (resolve relative to project root)
    path_section = raw_config['paths']
    path_config = PathConfig(
        assets=PROJECT_ROOT / path_section['assets'],
        sfx=PROJECT_ROOT / path_section['sfx'],
        overlays=PROJECT_ROOT / path_section['overlays'],
        fonts=PROJECT_ROOT / path_section['fonts'],
        output=PROJECT_ROOT / path_section['output'],
        temp=PROJECT_ROOT / path_section['temp'],
    )

    # Build content config
    content_section = raw_config['content']
    content_config = ContentConfig(
        niche=content_section['niche'],
        style=content_section['style'],
        max_duration=content_section['max_duration'],
        forbidden_intros=content_section['forbidden_intros'],
    )

    return Config(
        api=api_config,
        audio=audio_config,
        visual=visual_config,
        video=video_config,
        captions=caption_config,
        paths=path_config,
        content=content_config,
    )


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """
    Configure structured logging with rich formatting.

    Args:
        level: Logging level (default: INFO)

    Returns:
        Configured logger instance
    """
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[
            RichHandler(
                console=console,
                rich_tracebacks=True,
                show_time=True,
                show_path=False,
            )
        ],
    )

    logger = logging.getLogger("chronos")
    logger.setLevel(level)

    return logger


def get_logger() -> logging.Logger:
    """Get the chronos logger instance."""
    return logging.getLogger("chronos")


def ensure_directories(config: Config) -> None:
    """
    Ensure all required directories exist.

    Args:
        config: Configuration object with path settings
    """
    directories = [
        config.paths.assets,
        config.paths.sfx,
        config.paths.overlays,
        config.paths.fonts,
        config.paths.output,
        config.paths.temp,
    ]

    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)


def clean_temp_directory(config: Config) -> None:
    """
    Clean the temporary directory.

    Args:
        config: Configuration object with path settings
    """
    temp_dir = config.paths.temp
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)


def clean_video_temp_files(config: Config, video_id: str, date_str: str = None) -> None:
    """
    Clean temporary files for a specific video.

    Args:
        config: Configuration object with path settings
        video_id: Video ID whose temp files should be cleaned
        date_str: Optional date string for subfolder (e.g., "27 Dec 2025")
    """
    import glob

    if date_str:
        # Clean from date subfolder
        temp_dir = config.paths.temp / date_str
    else:
        # Clean from root temp folder
        temp_dir = config.paths.temp

    if not temp_dir.exists():
        return

    # Find and delete all files with video_id prefix
    pattern = str(temp_dir / f"{video_id}_*")
    for file_path in glob.glob(pattern):
        try:
            Path(file_path).unlink()
        except Exception as e:
            logger = get_logger()
            logger.warning(f"Failed to delete temp file {file_path}: {e}")


def has_temp_resources(config: Config, video_id: str, date_str: str = None) -> bool:
    """
    Check if temporary resources exist for a specific video.

    Args:
        config: Configuration object with path settings
        video_id: Video ID to check for
        date_str: Optional date string for subfolder (e.g., "27 Dec 2025")

    Returns:
        True if temp resources exist, False otherwise
    """
    import glob

    if date_str:
        # Check in date subfolder
        temp_dir = config.paths.temp / date_str
    else:
        # Check in root temp folder
        temp_dir = config.paths.temp

    if not temp_dir.exists():
        return False

    # Check if any files with video_id prefix exist
    pattern = str(temp_dir / f"{video_id}_*")
    return len(glob.glob(pattern)) > 0


def get_output_filename(config: Config, extension: str = "mp4") -> Path:
    """
    Generate output filename based on current date.

    Args:
        config: Configuration object with path settings
        extension: File extension (default: mp4)

    Returns:
        Path to output file (e.g., output/2024-12-16.mp4)
    """
    date_str = datetime.now().strftime("%Y-%m-%d")
    return config.paths.output / f"{date_str}.{extension}"


def sanitize_filename(title: str, max_length: int = 80) -> str:
    """
    Sanitize a string for use as a filename.

    Args:
        title: The title to sanitize
        max_length: Maximum filename length

    Returns:
        Safe filename string
    """
    # Remove or replace unsafe characters
    safe_title = re.sub(r'[<>:"/\\|?*]', '', title)
    # Replace multiple spaces with single space
    safe_title = re.sub(r'\s+', ' ', safe_title)
    # Remove leading/trailing whitespace
    safe_title = safe_title.strip()
    # Truncate if too long
    if len(safe_title) > max_length:
        safe_title = safe_title[:max_length].rsplit(' ', 1)[0]
    return safe_title


def get_dated_output_folder(config: Config, event_date: str = None) -> Path:
    """
    Get or create the output folder for a specific date.

    Creates folder structure: output/17 Dec 2025/

    Args:
        config: Configuration object with path settings
        event_date: Optional event date in MM-DD format (e.g., "12-20").
                   If provided, uses the event date; otherwise uses generation date.

    Returns:
        Path to the output folder for the specified date
    """
    if event_date:
        # Parse event_date (MM-DD format) and use current year
        try:
            month, day = event_date.split('-')
            year = datetime.now().year
            date_obj = datetime(year, int(month), int(day))
            date_str = date_obj.strftime("%d %b %Y")  # e.g., "27 Dec 2025"
        except (ValueError, AttributeError):
            # Fallback to current date if parsing fails
            date_str = datetime.now().strftime("%d %b %Y")
    else:
        date_str = datetime.now().strftime("%d %b %Y")  # e.g., "17 Dec 2025"

    output_folder = config.paths.output / date_str
    output_folder.mkdir(parents=True, exist_ok=True)
    return output_folder


def get_output_path_for_video(config: Config, title: str, event_date: str = None) -> tuple[Path, Path]:
    """
    Generate output paths for video and metadata based on YouTube title.

    Creates folder structure: output/17 Dec 2025/[sanitized_title].mp4

    Args:
        config: Configuration object with path settings
        title: YouTube video title
        event_date: Optional event date in MM-DD format (e.g., "12-20").
                   If provided, uses the event date for folder; otherwise uses generation date.

    Returns:
        Tuple of (video_path, metadata_path)
    """
    output_folder = get_dated_output_folder(config, event_date)
    safe_title = sanitize_filename(title)

    # If file already exists, add a number suffix
    base_video_path = output_folder / f"{safe_title}.mp4"
    base_metadata_path = output_folder / f"{safe_title}.json"

    if not base_video_path.exists():
        return base_video_path, base_metadata_path

    # Find next available number
    counter = 2
    while True:
        video_path = output_folder / f"{safe_title} ({counter}).mp4"
        metadata_path = output_folder / f"{safe_title} ({counter}).json"
        if not video_path.exists():
            return video_path, metadata_path
        counter += 1


def get_temp_path(config: Config, filename: str, video_id: str = None, date_str: str = None) -> Path:
    """
    Get path for a temporary file with optional video ID prefix and date subfolder.

    Args:
        config: Configuration object with path settings
        filename: Name of the temporary file
        video_id: Optional video ID to prefix the filename with
        date_str: Optional date string for subfolder (e.g., "27 Dec 2025")

    Returns:
        Full path to temporary file
    """
    # If video_id provided, prefix the filename
    if video_id:
        filename = f"{video_id}_{filename}"

    # If date_str provided, create subfolder
    if date_str:
        temp_dir = config.paths.temp / date_str
        temp_dir.mkdir(parents=True, exist_ok=True)
        return temp_dir / filename

    return config.paths.temp / filename


def get_sfx_file(config: Config, category: str) -> Optional[Path]:
    """
    Get a random SFX file from a category folder.

    This implements the "SFX Librarian" pattern to prevent auditory fatigue
    by randomly selecting from available sound variations.

    Args:
        config: Configuration object with path settings
        category: SFX category (e.g., "gunshot", "whoosh")

    Returns:
        Path to a random SFX file, or None if category doesn't exist or is empty
    """
    import random

    category_dir = config.paths.sfx / category

    if not category_dir.exists():
        get_logger().warning(f"SFX category not found: {category}")
        return None

    # Find all audio files in the category
    audio_extensions = {'.wav', '.mp3', '.ogg', '.flac'}
    audio_files = [
        f for f in category_dir.iterdir()
        if f.is_file() and f.suffix.lower() in audio_extensions
    ]

    if not audio_files:
        get_logger().warning(f"No audio files in SFX category: {category}")
        return None

    return random.choice(audio_files)


def get_overlay_file(config: Config, filename: str) -> Optional[Path]:
    """
    Get path to an overlay file.

    Args:
        config: Configuration object with path settings
        filename: Overlay filename (e.g., "film_grain.mp4", "vignette.png")

    Returns:
        Path to overlay file, or None if it doesn't exist
    """
    overlay_path = config.paths.overlays / filename

    if not overlay_path.exists():
        get_logger().warning(f"Overlay file not found: {filename}")
        return None

    return overlay_path


def get_font_path(config: Config) -> Optional[Path]:
    """
    Get path to the configured font file.

    Args:
        config: Configuration object with caption settings

    Returns:
        Path to font file, or None if it doesn't exist
    """
    font_path = config.paths.fonts / config.captions.font

    if not font_path.exists():
        get_logger().warning(f"Font file not found: {config.captions.font}")
        return None

    return font_path


def sanitize_filename(text: str, max_length: int = 50) -> str:
    """
    Sanitize a string for use as a filename.

    Args:
        text: Input text to sanitize
        max_length: Maximum length of the result

    Returns:
        Sanitized filename-safe string
    """
    # Remove or replace invalid characters
    sanitized = re.sub(r'[<>:"/\\|?*]', '', text)
    sanitized = re.sub(r'\s+', '_', sanitized)
    sanitized = sanitized.strip('._')

    # Truncate if necessary
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length].rstrip('_')

    return sanitized


def format_duration(seconds: float) -> str:
    """
    Format a duration in seconds to MM:SS format.

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted duration string
    """
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes:02d}:{secs:02d}"


class ProgressTracker:
    """Track and display progress for multi-step operations."""

    def __init__(self, total_steps: int, description: str = "Processing", callback=None):
        """
        Initialize progress tracker.

        Args:
            total_steps: Total number of steps to track
            description: Description of the overall operation
            callback: Optional callback function(step_name, progress_percent) for progress updates
        """
        self.total_steps = total_steps
        self.current_step = 0
        self.description = description
        self.logger = get_logger()
        self.callback = callback

    def update(self, step_name: str) -> None:
        """
        Update progress to the next step.

        Args:
            step_name: Name of the current step
        """
        self.current_step += 1
        progress = (self.current_step / self.total_steps) * 100
        self.logger.info(
            f"[{self.current_step}/{self.total_steps}] {step_name} ({progress:.0f}%)"
        )

        # Call callback if provided
        if self.callback:
            try:
                self.callback(step_name, int(progress))
            except Exception as e:
                self.logger.warning(f"Progress callback error: {e}")

    def complete(self) -> None:
        """Mark the operation as complete."""
        self.logger.info(f"{self.description} complete!")

        # Call callback with 100% completion
        if self.callback:
            try:
                self.callback("Complete", 100)
            except Exception as e:
                self.logger.warning(f"Progress callback error: {e}")
