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
from editor import Editor, CaptionWord
from studio_caption_generator import generate_captions, captions_to_srt, load_whisper_model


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

    def generate(self, specific_event: str = None, target_date: str = None, progress_callback=None) -> tuple[Path, Path]:
        """
        Run the complete video generation pipeline.

        Args:
            specific_event: Optional specific historical event to cover
            target_date: Optional target date in MM-DD format (e.g., "12-20" for December 20)
            progress_callback: Optional callback function(step_name, progress_percent) for progress updates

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
        # NOTE: Don't clean temp directory to allow regeneration from step
        # Temp files will be cleaned after successful upload via YouTube uploader
        # clean_temp_directory(self.config)

        progress = ProgressTracker(10, "Video Generation", callback=progress_callback)  # Added caption generation step

        try:
            # Step 1: Generate Viral Script with YouTube Metadata
            # Auto-retry if duration validation fails (too short/long)
            progress.update("Generating viral script with GPT-4o")

            MAX_SCRIPT_ATTEMPTS = 3
            script = None

            for attempt in range(1, MAX_SCRIPT_ATTEMPTS + 1):
                try:
                    self.logger.info(f"Script generation attempt {attempt}/{MAX_SCRIPT_ATTEMPTS}")
                    script = self.director.generate_script(specific_event, target_date)

                    # If we got here, validation passed
                    self.logger.info(f"✓ Script validated successfully on attempt {attempt}")
                    break

                except ValueError as e:
                    # Duration validation failed
                    if attempt < MAX_SCRIPT_ATTEMPTS:
                        self.logger.warning(f"Attempt {attempt} failed: {e}")
                        self.logger.info(f"Regenerating script (attempt {attempt + 1}/{MAX_SCRIPT_ATTEMPTS})...")
                        continue
                    else:
                        # Final attempt failed
                        self.logger.error(f"Failed to generate valid script after {MAX_SCRIPT_ATTEMPTS} attempts")
                        raise ValueError(
                            f"Script generation failed after {MAX_SCRIPT_ATTEMPTS} attempts. "
                            f"Last error: {e}"
                        )

            if not script:
                raise ValueError("Failed to generate script")

            self._log_script_summary(script)

            # Save script to temp for resume functionality
            self._save_script_to_temp(script)

            # Step 2: Generate Voiceovers
            progress.update("Generating voiceovers with ElevenLabs")
            voiceover_paths = self.audio_engine.generate_all_voiceovers(script.scenes)

            # Step 3: Get actual voiceover durations (sync video to audio)
            progress.update("Calculating scene durations from voiceovers")
            actual_scene_durations = []
            for i, (scene, vo_path) in enumerate(zip(script.scenes, voiceover_paths)):
                vo_duration = self.audio_engine.get_audio_duration(vo_path)
                actual_scene_durations.append(vo_duration)
                # Store actual duration in scene object
                scene.actual_duration = vo_duration

            self.logger.info(f"Scene durations (actual voice): {[f'{d:.1f}s' for d in actual_scene_durations]}")
            total_voice_duration = sum(actual_scene_durations)
            self.logger.info(f"Total voice duration: {total_voice_duration:.1f}s (estimated was {script.total_duration}s)")

            # CRITICAL VALIDATION: Check actual voice duration before expensive operations
            # This catches edge cases where GPT estimates were off
            if total_voice_duration < 40:
                raise ValueError(
                    f"❌ VOICEOVER TOO SHORT: Actual voice duration is {total_voice_duration:.1f}s "
                    f"(below 40s minimum). This video will underperform. "
                    f"Aborting before expensive image generation. Please regenerate."
                )
            elif total_voice_duration > 60:
                raise ValueError(
                    f"❌ VOICEOVER TOO LONG: Actual voice duration is {total_voice_duration:.1f}s "
                    f"(exceeds 60s YouTube Shorts limit). "
                    f"Aborting before expensive image generation. Please regenerate."
                )
            elif total_voice_duration < 45:
                self.logger.warning(
                    f"⚠️  Actual voice duration {total_voice_duration:.1f}s is on the SHORT side. "
                    f"May underperform, but within acceptable range. Continuing..."
                )
            elif total_voice_duration > 58:
                self.logger.warning(
                    f"⚠️  Actual voice duration {total_voice_duration:.1f}s is on the LONG side. "
                    f"Close to 60s limit, but acceptable. Continuing..."
                )
            else:
                self.logger.info(f"✓ Voice duration {total_voice_duration:.1f}s is in optimal range (45-58s)")

            # Step 3.5: Generate Studio-Quality Captions with Whisper Timing
            progress.update("Generating studio-quality captions with accurate timing")
            self.logger.info("Generating studio-quality captions for all scenes...")

            # Load Whisper model once for all scenes
            whisper_model = load_whisper_model("base")

            # Generate captions for each scene
            all_caption_words = []
            current_time_offset = 0.0

            for scene, vo_path, vo_duration in zip(script.scenes, voiceover_paths, actual_scene_durations):
                # Generate captions using Whisper word timestamps (syncs with actual speech)
                # Use 25 chars max to prevent overflow on narrow screens (YouTube Shorts)
                captions = generate_captions(
                    audio_path=str(vo_path),
                    script_text=scene.voiceover,  # TTS-friendly from GPT-4
                    max_chars_per_line=25,  # Safe limit prevents caption overflow
                    model=whisper_model
                )

                # Convert to CaptionWord format expected by Editor
                for caption in captions:
                    # Split caption text into words and estimate timing
                    words_in_caption = caption.text.split()
                    word_duration = (caption.end - caption.start) / len(words_in_caption)

                    for i, word in enumerate(words_in_caption):
                        word_start = current_time_offset + caption.start + (i * word_duration)
                        word_end = word_start + word_duration

                        caption_word = CaptionWord(
                            word=word,  # Already uppercase, no punctuation
                            start=word_start,
                            end=word_end
                        )
                        all_caption_words.append(caption_word)

                current_time_offset += vo_duration
                self.logger.info(f"  Scene {scene.id}: {len(captions)} caption segments")

            self.logger.info(f"✓ Generated {len(all_caption_words)} caption words with simple distribution")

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
            # Use AI-generated BGM prompt if available, otherwise fallback
            bgm_prompt = script.bgm_prompt if script.bgm_prompt else self.director._fallback_bgm_prompt(script.bgm_mood)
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
                caption_words=all_caption_words,  # Use smart captions with forced alignment
            )

            # Get output paths based on YouTube title (organized by date folder)
            # Use event date (target_date) instead of generation date for folder organization
            yt_title = script.youtube_metadata.title if script.youtube_metadata else script.title
            video_path, metadata_path = get_output_path_for_video(self.config, yt_title, target_date)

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
            'bgm_prompt': script.bgm_prompt,  # AI-generated BGM prompt
            'source_url': script.source_url,
            'source_title': script.source_title,
            'scenes': [
                {
                    'id': s.id,
                    'duration': s.duration,  # Estimated duration from GPT
                    'actual_duration': s.actual_duration,  # Actual duration from generated voice
                    'voiceover': s.voiceover,
                    'visual_prompt': s.visual_prompt,
                    'sfx': s.sfx,
                    'sfx_prompt': s.sfx_prompt,  # AI-generated SFX prompt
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

        Includes full scene data with AI-generated prompts for traceability.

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

        # Calculate actual duration from scene data
        actual_durations = [s.actual_duration for s in script.scenes if s.actual_duration is not None]
        total_actual_duration = sum(actual_durations) if actual_durations else script.total_duration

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
            "duration_seconds": int(total_actual_duration),  # Actual total duration from voice
            "estimated_duration": script.total_duration,  # Original GPT estimate
            "generated_at": datetime.now().isoformat(),
            "video_file": str(video_path),
            "video_filename": video_path.name,  # Just the filename for easy reference
            "uploaded": False,  # Flag for uploader to track status
            # Source attribution for fact-checked content
            "source_url": script.source_url,
            "source_title": script.source_title,
            "fact_checked": script.source_url is not None,
            # AI-generated audio prompts
            "bgm_mood": script.bgm_mood,
            "bgm_prompt": script.bgm_prompt,
            # Full scene data with AI-generated prompts for traceability
            "scenes": [
                {
                    "id": s.id,
                    "duration": s.duration,  # Estimated duration from GPT
                    "actual_duration": s.actual_duration,  # Actual duration from generated voice
                    "voiceover": s.voiceover,
                    "visual_prompt": s.visual_prompt,
                    "sfx": s.sfx,
                    "sfx_prompt": s.sfx_prompt,
                }
                for s in script.scenes
            ],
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
  python src/main.py --date "12-20"           Generate video for December 20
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
        "--date",
        type=str,
        help="Target date in MM-DD format (e.g., '12-20' for December 20) to generate video for that historical date",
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
            video_path, metadata_path = chronos.generate(args.event, args.date)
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
