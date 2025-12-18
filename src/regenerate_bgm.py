#!/usr/bin/env python3
"""
BGM Regeneration Tool
=====================
Regenerates ONLY the background music and remixes it with existing audio assets.

Use this when:
- The BGM has unwanted sounds (screaming, noise, etc.)
- You want to try a different mood/style for the BGM
- The BGM doesn't match the video tone

This script:
1. Loads existing voiceovers from temp
2. Generates NEW BGM with TangoFlux (can specify custom prompt)
3. Optionally regenerates SFX
4. Remixes audio with existing voice
5. Reattaches to existing final video OR re-renders

Usage:
    python src/regenerate_bgm.py                           # Regenerate with default prompt
    python src/regenerate_bgm.py --prompt "dark ambient"   # Custom BGM prompt
    python src/regenerate_bgm.py --regenerate-sfx          # Also regenerate all SFX
    python src/regenerate_bgm.py --no-sfx                  # Skip SFX entirely
    python src/regenerate_bgm.py --remix-only              # Just remix, don't render video
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import (
    Config,
    load_config,
    setup_logging,
    get_logger,
    ensure_directories,
    get_temp_path,
    get_output_path_for_video,
)
from director import Director, Scene, Script, YouTubeMetadata
from audio_engine import AudioEngine


def load_script_from_temp(config: Config) -> Script:
    """Load script from temp directory."""
    script_path = config.paths.temp / "script.json"

    if not script_path.exists():
        raise FileNotFoundError(
            f"Script not found at {script_path}. "
            "Run the main pipeline first to generate assets."
        )

    with open(script_path, 'r') as f:
        data = json.load(f)

    scenes = []
    for s in data.get('scenes', []):
        scenes.append(Scene(
            id=s['id'],
            duration=s['duration'],
            voiceover=s['voiceover'],
            visual_prompt=s['visual_prompt'],
            sfx=s.get('sfx'),
        ))

    yt_meta = None
    if data.get('youtube_metadata'):
        yt = data['youtube_metadata']
        yt_meta = YouTubeMetadata(
            title=yt['title'],
            description=yt['description'],
            tags=yt['tags'],
            hashtags=yt['hashtags'],
        )

    return Script(
        title=data['title'],
        topic=data['topic'],
        bgm_mood=data['bgm_mood'],
        scenes=scenes,
        youtube_metadata=yt_meta,
        source_url=data.get('source_url'),
        source_title=data.get('source_title'),
    )


def replace_audio_in_video(video_path: Path, new_audio_path: Path, output_path: Path) -> Path:
    """
    Replace audio track in existing video using ffmpeg.

    Args:
        video_path: Path to input video
        new_audio_path: Path to new audio file
        output_path: Path for output video

    Returns:
        Path to output video
    """
    logger = get_logger()
    logger.info(f"Replacing audio in video: {video_path}")

    cmd = [
        "ffmpeg",
        "-y",  # Overwrite output
        "-i", str(video_path),  # Input video
        "-i", str(new_audio_path),  # New audio
        "-c:v", "copy",  # Copy video stream (no re-encoding)
        "-map", "0:v:0",  # Use video from first input
        "-map", "1:a:0",  # Use audio from second input
        "-shortest",  # Match shortest stream duration
        str(output_path),
    ]

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
        )
        logger.info(f"Audio replaced successfully: {output_path}")
        return output_path
    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg failed: {e.stderr}")
        raise


def regenerate_bgm(
    config: Config,
    custom_prompt: str = None,
    regenerate_sfx: bool = False,
    skip_sfx: bool = False,
    remix_only: bool = False,
    existing_video: Path = None,
):
    """
    Regenerate BGM and remix with existing audio assets.

    Args:
        config: Application configuration
        custom_prompt: Custom BGM prompt (overrides script's bgm_mood)
        regenerate_sfx: Whether to regenerate all SFX
        skip_sfx: Whether to skip SFX entirely
        remix_only: Only remix audio, don't render video
        existing_video: Path to existing video to replace audio in
    """
    logger = get_logger()
    start_time = datetime.now()

    logger.info("=" * 60)
    logger.info("CHRONOS BGM REGENERATION")
    logger.info(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    ensure_directories(config)

    # Load existing script
    logger.info("Loading existing script from temp...")
    script = load_script_from_temp(config)
    logger.info(f"Script: {script.title}")

    # Initialize audio engine
    audio_engine = AudioEngine(config)

    # Check for existing voiceovers
    voiceover_paths = []
    for scene in script.scenes:
        vo_path = config.paths.temp / f"voice_scene_{scene.id}.mp3"
        if not vo_path.exists():
            raise FileNotFoundError(
                f"Voiceover not found: {vo_path}. "
                "Run the main pipeline first."
            )
        voiceover_paths.append(vo_path)

    logger.info(f"Found {len(voiceover_paths)} existing voiceovers")

    # Calculate durations from voiceovers
    actual_scene_durations = []
    for vo_path in voiceover_paths:
        vo_duration = audio_engine.get_audio_duration(vo_path)
        actual_scene_durations.append(vo_duration)

    logger.info(f"Scene durations: {[f'{d:.1f}s' for d in actual_scene_durations]}")

    # Add buffer for video duration
    ENDING_BUFFER = 2.0
    video_scene_durations = actual_scene_durations.copy()
    video_scene_durations[-1] += ENDING_BUFFER

    total_video_duration = sum(video_scene_durations)
    bgm_duration = int(total_video_duration) + 2

    # Check for existing concatenated voice
    voice_concat_path = config.paths.temp / "voice_concatenated.wav"
    if voice_concat_path.exists():
        voice_path = voice_concat_path
        logger.info(f"Using existing concatenated voice: {voice_path}")
    else:
        logger.info("Concatenating voiceovers...")
        voice_path, _ = audio_engine.concatenate_voiceovers(
            voiceover_paths, actual_scene_durations
        )

    # Determine BGM prompt
    if custom_prompt:
        bgm_prompt = custom_prompt
        logger.info(f"Using custom BGM prompt: '{bgm_prompt}'")
    else:
        # Use enhanced version of script's bgm_mood
        director = Director(config)
        bgm_prompt = director.enhance_bgm_prompt(script.bgm_mood)
        logger.info(f"Using enhanced script BGM mood: '{bgm_prompt[:50]}...'")

    # Generate NEW BGM
    logger.info("=" * 60)
    logger.info("GENERATING NEW BGM WITH TANGOFLUX")
    logger.info("=" * 60)

    # Delete old BGM to force regeneration
    old_bgm = config.paths.temp / "bgm_generated.wav"
    if old_bgm.exists():
        old_bgm.unlink()
        logger.info("Deleted old BGM file")

    bgm_path = audio_engine.generate_bgm(bgm_prompt, duration=bgm_duration)
    logger.info(f"New BGM generated: {bgm_path}")

    # Handle SFX
    sfx_segments = []

    if skip_sfx:
        logger.info("Skipping SFX (--no-sfx flag)")
    elif regenerate_sfx:
        logger.info("=" * 60)
        logger.info("REGENERATING ALL SFX WITH TANGOFLUX")
        logger.info("=" * 60)

        # Delete old SFX files
        for sfx_file in config.paths.temp.glob("sfx_scene_*.wav"):
            sfx_file.unlink()
            logger.info(f"Deleted old SFX: {sfx_file}")

        sfx_segments = audio_engine.generate_scene_sfx(
            script.scenes, actual_scene_durations
        )
        logger.info(f"Generated {len(sfx_segments)} new SFX")
    else:
        # Load existing SFX
        logger.info("Loading existing SFX...")
        current_position_ms = 0
        for scene, duration in zip(script.scenes, actual_scene_durations):
            if scene.sfx:
                sfx_path = config.paths.temp / f"sfx_scene_{scene.id}.wav"
                if sfx_path.exists():
                    sfx_position = current_position_ms + 200
                    sfx_segments.append((sfx_path, sfx_position))
                    logger.info(f"Loaded SFX for scene {scene.id}: {sfx_path}")
                else:
                    logger.warning(f"SFX not found for scene {scene.id}: {sfx_path}")
            current_position_ms += int(duration * 1000)

    # Mix new audio
    logger.info("=" * 60)
    logger.info("MIXING NEW AUDIO TRACK")
    logger.info("=" * 60)

    final_audio_path = audio_engine.mix_audio(
        voice_path,
        bgm_path,
        sfx_segments=sfx_segments if not skip_sfx else None,
        apply_ending_fade=True,
        total_video_duration=total_video_duration,
    )

    logger.info(f"New audio mix created: {final_audio_path}")

    if remix_only:
        logger.info("=" * 60)
        logger.info("REMIX COMPLETE (--remix-only flag)")
        logger.info(f"New audio file: {final_audio_path}")
        logger.info("=" * 60)
        return final_audio_path, None

    # Find existing video to replace audio
    if existing_video is None:
        # Look in temp directory first
        temp_video = config.paths.temp / "final_video.mp4"
        if temp_video.exists():
            existing_video = temp_video
        else:
            # Look in output directory
            from utils import get_dated_output_folder
            output_folder = get_dated_output_folder(config)
            video_files = list(output_folder.glob("*.mp4"))
            if video_files:
                existing_video = video_files[-1]  # Use most recent
                logger.info(f"Found existing video: {existing_video}")
            else:
                raise FileNotFoundError(
                    "No existing video found. Use --remix-only to just create audio, "
                    "or run the main pipeline first."
                )

    if not existing_video.exists():
        raise FileNotFoundError(f"Video not found: {existing_video}")

    logger.info(f"Replacing audio in: {existing_video}")

    # Create output path
    yt_title = script.youtube_metadata.title if script.youtube_metadata else script.title
    output_video_path, metadata_path = get_output_path_for_video(config, f"{yt_title}_remixed")

    # Replace audio in video
    replace_audio_in_video(existing_video, final_audio_path, output_video_path)

    # Log completion
    elapsed = datetime.now() - start_time
    logger.info("=" * 60)
    logger.info("BGM REGENERATION COMPLETE")
    logger.info(f"Video: {output_video_path}")
    logger.info(f"Duration: {elapsed.total_seconds():.1f}s")
    logger.info("=" * 60)

    return final_audio_path, output_video_path


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Regenerate BGM and remix with existing video",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/regenerate_bgm.py                           # Regenerate with default mood
  python src/regenerate_bgm.py --prompt "dark ambient, mysterious, no vocals"
  python src/regenerate_bgm.py --regenerate-sfx          # Also regenerate all SFX
  python src/regenerate_bgm.py --no-sfx                  # Skip SFX entirely
  python src/regenerate_bgm.py --remix-only              # Just create audio file
  python src/regenerate_bgm.py --video path/to/video.mp4 # Specify video to remix

BGM Prompt Tips:
  - Be specific about what you DON'T want: "no vocals, no screaming"
  - Include tempo: "slow tempo, building tension"
  - Include instruments: "strings, piano, ambient pads"
  - Include mood: "dark, mysterious, cinematic, suspenseful"
        """,
    )

    parser.add_argument(
        "--prompt",
        type=str,
        help="Custom BGM prompt (overrides script's bgm_mood)",
    )

    parser.add_argument(
        "--regenerate-sfx",
        action="store_true",
        help="Also regenerate all sound effects",
    )

    parser.add_argument(
        "--no-sfx",
        action="store_true",
        help="Skip SFX entirely (silent except voice and BGM)",
    )

    parser.add_argument(
        "--remix-only",
        action="store_true",
        help="Only create remixed audio, don't attach to video",
    )

    parser.add_argument(
        "--video",
        type=str,
        help="Path to existing video to replace audio in",
    )

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    # Setup logging
    import logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(log_level)
    logger = get_logger()

    # Load config
    config = load_config()

    # Check temp directory
    if not config.paths.temp.exists():
        print("❌ Temp directory not found. Run 'python src/main.py' first.")
        sys.exit(1)

    # Check for script
    script_path = config.paths.temp / "script.json"
    if not script_path.exists():
        # Try to create from resume_pipeline info
        print("⚠️  Script JSON not found. Run the pipeline to generate it first,")
        print("   or use 'python src/resume_pipeline.py --status' to check status.")
        sys.exit(1)

    try:
        video_path = Path(args.video) if args.video else None

        audio_path, output_video = regenerate_bgm(
            config,
            custom_prompt=args.prompt,
            regenerate_sfx=args.regenerate_sfx,
            skip_sfx=args.no_sfx,
            remix_only=args.remix_only,
            existing_video=video_path,
        )

        print("\n" + "=" * 60)
        print("✓ BGM REGENERATION COMPLETE")
        print("=" * 60)
        print(f"  Audio: {audio_path}")
        if output_video:
            print(f"  Video: {output_video}")
        print("=" * 60 + "\n")

    except FileNotFoundError as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.exception("BGM regeneration failed")
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
