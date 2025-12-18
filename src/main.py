#!/usr/bin/env python3
"""
Chronos: Automated Studio-Grade YouTube Shorts Generator
=========================================================

Entry point and orchestration for the video generation pipeline.
Generates viral-optimized dark history content with AI-powered
audio, visuals, and YouTube metadata.

Usage:
    python src/main.py                    # Generate video for today
    python src/main.py --event "..."      # Generate video for specific event
    python src/main.py --dry-run          # Test pipeline without generation
"""

import argparse
import json
import shutil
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
    clean_temp_directory,
    get_output_path_for_video,
    ProgressTracker,
    format_duration,
)
from director import Director, Script, YouTubeMetadata
from audio_engine import AudioEngine
from visual_engine import VisualEngine
from editor import Editor


class Chronos:
    """
    Main orchestrator for the Chronos video generation pipeline.

    Produces studio-grade YouTube Shorts with:
    - AI-generated scripts optimized for virality
    - TangoFlux AI music and dynamic SFX
    - DALL-E 3 visuals with Ken Burns effects
    - ElevenLabs voice synthesis
    - Professional audio mixing with smooth transitions
    - YouTube-optimized metadata for auto-upload
    """

    def __init__(self, config: Config):
        """
        Initialize Chronos with configuration.

        Args:
            config: Application configuration
        """
        self.config = config
        self.logger = get_logger()

        # Initialize modules
        self.director = Director(config)
        self.audio_engine = AudioEngine(config)
        self.visual_engine = VisualEngine(
            config,
            prompt_refiner=self.director.refine_visual_prompt,
        )
        self.editor = Editor(config)

    def generate(self, specific_event: str = None) -> tuple[Path, Path]:
        """
        Run the complete video generation pipeline.

        Args:
            specific_event: Optional specific historical event to cover

        Returns:
            Tuple of (video_path, metadata_path)
        """
        start_time = datetime.now()
        self.logger.info("=" * 60)
        self.logger.info("CHRONOS STUDIO-GRADE VIDEO GENERATION")
        self.logger.info(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info("=" * 60)

        # Setup
        ensure_directories(self.config)
        clean_temp_directory(self.config)

        progress = ProgressTracker(9, "Video Generation")

        try:
            # Step 1: Generate Viral Script with YouTube Metadata
            progress.update("Generating viral script with GPT-4o")
            script = self.director.generate_script(specific_event)
            self._log_script_summary(script)

            # Save script to temp for resume functionality
            self._save_script_to_temp(script)

            # Step 2: Generate Voiceovers
            progress.update("Generating voiceovers with ElevenLabs")
            voiceover_paths = self.audio_engine.generate_all_voiceovers(script.scenes)

            # Step 3: Get actual voiceover durations (sync video to audio)
            progress.update("Calculating scene durations from voiceovers")
            actual_scene_durations = []
            for vo_path in voiceover_paths:
                vo_duration = self.audio_engine.get_audio_duration(vo_path)
                actual_scene_durations.append(vo_duration)

            self.logger.info(f"Scene durations (voice): {[f'{d:.1f}s' for d in actual_scene_durations]}")

            # Add 2s buffer to the LAST scene for smooth ending
            # This extends the animation after voiceover ends, with BGM continuing
            ENDING_BUFFER = 2.0
            video_scene_durations = actual_scene_durations.copy()
            video_scene_durations[-1] += ENDING_BUFFER
            self.logger.info(f"Last scene extended by {ENDING_BUFFER}s for smooth ending")

            # Concatenate voiceovers (using original durations - voice doesn't extend)
            voice_path, voice_segments = self.audio_engine.concatenate_voiceovers(
                voiceover_paths, actual_scene_durations
            )

            # Calculate BGM duration - must cover the extended video duration
            voice_duration = self.audio_engine.get_audio_duration(voice_path)
            total_video_duration = sum(video_scene_durations)
            bgm_duration = int(total_video_duration) + 2  # Small extra buffer
            self.logger.info(f"Voice: {voice_duration:.1f}s, Video: {total_video_duration:.1f}s, BGM: {bgm_duration}s")

            # Step 4: Generate Background Music with TangoFlux
            progress.update("Generating AI background music with TangoFlux")
            bgm_prompt = self.director.enhance_bgm_prompt(script.bgm_mood)
            bgm_path = self.audio_engine.generate_bgm(bgm_prompt, duration=bgm_duration)

            # Step 5: Generate Dynamic SFX with TangoFlux
            progress.update("Generating AI sound effects with TangoFlux")
            sfx_segments = self.audio_engine.generate_scene_sfx(
                script.scenes, actual_scene_durations
            )
            self.logger.info(f"Generated {len(sfx_segments)} dynamic SFX")

            # Step 6: Generate Visual Assets
            progress.update("Generating visuals with DALL-E 3")
            image_paths = self.visual_engine.generate_all_images(script.scenes)

            # Step 7: Mix final audio with smooth ending fade
            # Pass the total video duration so BGM extends to cover the 2s buffer
            progress.update("Studio-grade audio mixing")
            final_audio_path = self.audio_engine.mix_audio(
                voice_path,
                bgm_path,
                sfx_segments=sfx_segments,
                apply_ending_fade=True,  # Smooth ending
                total_video_duration=total_video_duration,  # Extend BGM to match video
            )

            # Step 8: Process Visuals with Ken Burns
            # Use video_scene_durations (with 2s buffer on last scene)
            progress.update("Applying Ken Burns effects and color grading")
            processed_scenes = []

            for i, (scene, image_path, duration) in enumerate(
                zip(script.scenes, image_paths, video_scene_durations)
            ):
                self.logger.info(f"Processing scene {scene.id} ({duration:.1f}s)")
                frames = self.visual_engine.process_scene(
                    image_path,
                    scene.id,
                    duration,
                    self.config.video.fps,
                )
                processed_scenes.append((frames, duration))

            # Step 9: Composite and Render with Visual Fade
            progress.update("Compositing and rendering final video")
            temp_video_path = self.editor.render_final_video(
                processed_scenes,
                final_audio_path,
                voice_path,
            )

            # Get output paths based on YouTube title (organized by date folder)
            yt_title = script.youtube_metadata.title if script.youtube_metadata else script.title
            video_path, metadata_path = get_output_path_for_video(self.config, yt_title)

            # Move video to output directory
            shutil.move(str(temp_video_path), str(video_path))

            # Save YouTube metadata for auto-upload
            self._save_youtube_metadata(script, video_path, metadata_path)
            output_path = video_path

            # NOTE: Temp files are preserved for debugging and resume functionality
            # To manually clean: python -c "from utils import clean_temp_directory, load_config; clean_temp_directory(load_config())"
            # clean_temp_directory(self.config)

            # Complete
            progress.complete()

            elapsed = datetime.now() - start_time
            self.logger.info("=" * 60)
            self.logger.info("GENERATION COMPLETE")
            self.logger.info(f"Video: {output_path}")
            self.logger.info(f"Metadata: {metadata_path}")
            self.logger.info(f"Duration: {format_duration(elapsed.total_seconds())}")
            self.logger.info("=" * 60)

            # Print YouTube metadata for easy access
            self._print_youtube_metadata(script.youtube_metadata)

            return output_path, metadata_path

        except Exception as e:
            self.logger.error(f"Generation failed: {e}")
            self.logger.exception("Full traceback:")
            raise

    def _log_script_summary(self, script: Script) -> None:
        """Log a summary of the generated script."""
        self.logger.info("-" * 40)
        self.logger.info(f"Script: {script.title}")
        self.logger.info(f"Topic: {script.topic}")
        self.logger.info(f"Scenes: {len(script.scenes)}")
        self.logger.info(f"Duration: {script.total_duration}s")
        self.logger.info(f"BGM Mood: {script.bgm_mood[:50]}...")
        if script.youtube_metadata:
            self.logger.info(f"YT Title: {script.youtube_metadata.title}")
        self.logger.info("-" * 40)

    def _save_script_to_temp(self, script: Script) -> None:
        """
        Save script to temp directory as JSON for resume functionality.

        Args:
            script: The generated script
        """
        script_path = self.config.paths.temp / "script.json"

        data = {
            'title': script.title,
            'topic': script.topic,
            'bgm_mood': script.bgm_mood,
            'source_url': script.source_url,
            'source_title': script.source_title,
            'scenes': [
                {
                    'id': s.id,
                    'duration': s.duration,
                    'voiceover': s.voiceover,
                    'visual_prompt': s.visual_prompt,
                    'sfx': s.sfx,
                }
                for s in script.scenes
            ],
            'youtube_metadata': {
                'title': script.youtube_metadata.title,
                'description': script.youtube_metadata.description,
                'tags': script.youtube_metadata.tags,
                'hashtags': script.youtube_metadata.hashtags,
            } if script.youtube_metadata else None,
        }

        with open(script_path, 'w') as f:
            json.dump(data, f, indent=2)

        self.logger.info(f"Script saved to temp: {script_path}")

    def _save_youtube_metadata(self, script: Script, video_path: Path, metadata_path: Path) -> Path:
        """
        Save YouTube metadata to a JSON file for auto-upload integration.

        Args:
            script: Script with YouTube metadata
            video_path: Path to the generated video
            metadata_path: Path where to save the metadata JSON

        Returns:
            Path to the metadata JSON file
        """
        metadata = script.youtube_metadata
        if metadata is None:
            # Generate default metadata if missing
            metadata = YouTubeMetadata(
                title=script.title,
                description=f"{script.topic}\n\n#DarkHistory #Shorts",
                tags=['history', 'shorts', 'darkhistory'],
                hashtags=['#DarkHistory', '#Shorts'],
            )

        # Build the metadata dictionary for YouTube upload
        youtube_data = {
            "title": metadata.title,
            "description": metadata.description,
            "tags": metadata.tags,
            "hashtags": metadata.hashtags,
            "category": "27",  # Education category
            "privacy": "public",
            "shorts": True,
            "script_title": script.title,
            "script_topic": script.topic,
            "duration_seconds": script.total_duration,
            "generated_at": datetime.now().isoformat(),
            "video_file": str(video_path),
            "video_filename": video_path.name,  # Just the filename for easy reference
            "uploaded": False,  # Flag for uploader to track status
            # Source attribution for fact-checked content
            "source_url": script.source_url,
            "source_title": script.source_title,
            "fact_checked": script.source_url is not None,
        }

        with open(metadata_path, 'w') as f:
            json.dump(youtube_data, f, indent=2)

        self.logger.info(f"YouTube metadata saved: {metadata_path}")
        return metadata_path

    def _print_youtube_metadata(self, metadata: YouTubeMetadata) -> None:
        """Print YouTube metadata for easy copy-paste."""
        if metadata is None:
            return

        print("\n" + "=" * 60)
        print("YOUTUBE METADATA (Ready for Upload)")
        print("=" * 60)
        print(f"\nTITLE:\n{metadata.title}")
        print(f"\nDESCRIPTION:\n{metadata.description}")
        print(f"\nTAGS:\n{', '.join(metadata.tags)}")
        print(f"\nHASHTAGS:\n{' '.join(metadata.hashtags)}")
        print("=" * 60 + "\n")

    def dry_run(self, specific_event: str = None) -> None:
        """
        Perform a dry run of the pipeline (script generation only).

        Args:
            specific_event: Optional specific historical event
        """
        self.logger.info("=" * 60)
        self.logger.info("CHRONOS DRY RUN")
        self.logger.info("=" * 60)

        # Generate script only
        script = self.director.generate_script(specific_event)

        self.logger.info("\n" + "=" * 60)
        self.logger.info("GENERATED SCRIPT (TOON FORMAT)")
        self.logger.info("=" * 60)
        print(script.to_toml())

        self.logger.info("\n" + "=" * 60)
        self.logger.info("SCRIPT ANALYSIS")
        self.logger.info("=" * 60)
        self.logger.info(f"Title: {script.title}")
        self.logger.info(f"Topic: {script.topic}")
        self.logger.info(f"Total Duration: {script.total_duration}s")
        self.logger.info(f"Number of Scenes: {len(script.scenes)}")

        for scene in script.scenes:
            self.logger.info(f"\nScene {scene.id}:")
            self.logger.info(f"  Duration: {scene.duration}s")
            self.logger.info(f"  Voiceover: {scene.voiceover[:80]}...")
            self.logger.info(f"  SFX: {scene.sfx or 'None'}")

        # Print YouTube metadata
        if script.youtube_metadata:
            self._print_youtube_metadata(script.youtube_metadata)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Chronos: Automated Studio-Grade YouTube Shorts Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/main.py                          Generate video for today
  python src/main.py --event "Titanic sinks"  Generate video for specific event
  python src/main.py --dry-run                Test script generation only
  python src/main.py --verbose                Enable debug logging
        """,
    )

    parser.add_argument(
        "--event",
        type=str,
        help="Specific historical event to cover (overrides date-based selection)",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate script only without producing video",
    )

    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to custom config file",
    )

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose (debug) logging",
    )

    args = parser.parse_args()

    # Setup logging
    import logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(log_level)
    logger = get_logger()

    try:
        # Load configuration
        config_path = Path(args.config) if args.config else None
        config = load_config(config_path)

        # Initialize and run
        chronos = Chronos(config)

        if args.dry_run:
            chronos.dry_run(args.event)
        else:
            video_path, metadata_path = chronos.generate(args.event)
            logger.info(f"\nVideo saved to: {video_path}")
            logger.info(f"Metadata saved to: {metadata_path}")

    except FileNotFoundError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        logger.error("Please check your config.yaml and ensure API keys are set")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("\nGeneration cancelled by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        logger.exception("Full traceback:")
        sys.exit(1)


if __name__ == "__main__":
    main()
