#!/usr/bin/env python3
"""
Resume Pipeline Tool
====================
Resume the Chronos video generation pipeline from any step.

Uses existing temp files from a previous (interrupted or incomplete) run
to continue the pipeline without regenerating already-created assets.

Usage:
    python src/resume_pipeline.py                    # Auto-detect and resume
    python src/resume_pipeline.py --from-step 4     # Resume from step 4 (BGM generation)
    python src/resume_pipeline.py --list-steps      # List all pipeline steps
    python src/resume_pipeline.py --status          # Show status of temp files

Pipeline Steps:
    1. Script Generation (GPT-4o)
    2. Voiceover Generation (ElevenLabs)
    3. Duration Calculation
    4. BGM Generation (TangoFlux)
    5. SFX Generation (TangoFlux)
    6. Visual Generation (DALL-E 3)
    7. Audio Mixing
    8. Ken Burns Effects
    9. Final Rendering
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
    get_output_path_for_video,
    get_temp_path,
    ProgressTracker,
    format_duration,
)
from director import Director, Script, parse_toon
from audio_engine import AudioEngine
from visual_engine import VisualEngine
from editor import Editor


PIPELINE_STEPS = {
    1: "Script Generation (GPT-4o)",
    2: "Voiceover Generation (ElevenLabs)",
    3: "Duration Calculation",
    4: "BGM Generation (TangoFlux)",
    5: "SFX Generation (TangoFlux)",
    6: "Visual Generation (DALL-E 3)",
    7: "Audio Mixing",
    8: "Ken Burns Effects",
    9: "Final Rendering",
}


def list_steps():
    """Print all pipeline steps."""
    print("\n" + "=" * 60)
    print("CHRONOS PIPELINE STEPS")
    print("=" * 60)
    for step_id, step_name in PIPELINE_STEPS.items():
        print(f"  {step_id}. {step_name}")
    print("=" * 60 + "\n")


def check_temp_status(config: Config):
    """Check and display status of temp files."""
    temp_dir = config.paths.temp

    print("\n" + "=" * 60)
    print("TEMP FILE STATUS")
    print("=" * 60)

    if not temp_dir.exists():
        print("  ❌ Temp directory does not exist")
        print("  Run 'python src/main.py' first to generate assets")
        return {}

    status = {}

    # Check for script
    script_path = temp_dir / "script.json"
    status['script'] = script_path.exists()
    print(f"  {'✓' if status['script'] else '❌'} Script: {script_path}")

    # Check for voiceovers
    voiceover_files = list(temp_dir.glob("voice_scene_*.mp3"))
    status['voiceovers'] = len(voiceover_files)
    print(f"  {'✓' if voiceover_files else '❌'} Voiceovers: {len(voiceover_files)} files")

    # Check for concatenated voice
    voice_concat = temp_dir / "voice_concatenated.wav"
    status['voice_concat'] = voice_concat.exists()
    print(f"  {'✓' if status['voice_concat'] else '❌'} Voice Concat: {voice_concat}")

    # Check for BGM
    bgm_path = temp_dir / "bgm_generated.wav"
    status['bgm'] = bgm_path.exists()
    print(f"  {'✓' if status['bgm'] else '❌'} BGM: {bgm_path}")

    # Check for SFX
    sfx_files = list(temp_dir.glob("sfx_scene_*.wav"))
    status['sfx'] = len(sfx_files)
    print(f"  {'✓' if sfx_files else '❌'} SFX: {len(sfx_files)} files")

    # Check for images
    image_files = list(temp_dir.glob("scene_*.png"))
    status['images'] = len(image_files)
    print(f"  {'✓' if image_files else '❌'} Images: {len(image_files)} files")

    # Check for final audio
    final_audio = temp_dir / "final_audio.wav"
    status['final_audio'] = final_audio.exists()
    print(f"  {'✓' if status['final_audio'] else '❌'} Final Audio: {final_audio}")

    # Check for final video
    final_video = temp_dir / "final_video.mp4"
    status['final_video'] = final_video.exists()
    print(f"  {'✓' if status['final_video'] else '❌'} Final Video: {final_video}")

    print("=" * 60)

    # Determine recommended start step
    if not status['script']:
        print("  📌 Recommended: Start from step 1 (Script Generation)")
    elif status['voiceovers'] == 0:
        print("  📌 Recommended: Start from step 2 (Voiceover Generation)")
    elif not status['bgm']:
        print("  📌 Recommended: Start from step 4 (BGM Generation)")
    elif status['sfx'] == 0:
        print("  📌 Recommended: Start from step 5 (SFX Generation)")
    elif status['images'] == 0:
        print("  📌 Recommended: Start from step 6 (Visual Generation)")
    elif not status['final_audio']:
        print("  📌 Recommended: Start from step 7 (Audio Mixing)")
    elif not status['final_video']:
        print("  📌 Recommended: Start from step 9 (Final Rendering)")
    else:
        print("  ✓ All assets present. Pipeline complete!")

    print("=" * 60 + "\n")

    return status


def load_script_from_temp(config: Config) -> Script:
    """Load script from temp directory."""
    script_path = config.paths.temp / "script.json"

    if not script_path.exists():
        raise FileNotFoundError(
            f"Script not found at {script_path}. "
            "Run the pipeline from step 1 first."
        )

    with open(script_path, 'r') as f:
        data = json.load(f)

    # Reconstruct Script object from JSON
    from director import Scene, YouTubeMetadata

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


def save_script_to_temp(config: Config, script: Script):
    """Save script to temp directory for later resume."""
    script_path = config.paths.temp / "script.json"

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


def resume_pipeline(config: Config, from_step: int = 1):
    """
    Resume the pipeline from a specific step.

    Args:
        config: Application configuration
        from_step: Step number to start from (1-9)
    """
    logger = get_logger()
    start_time = datetime.now()

    logger.info("=" * 60)
    logger.info(f"CHRONOS PIPELINE RESUME (from step {from_step})")
    logger.info(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    ensure_directories(config)

    # Initialize modules
    director = Director(config)
    audio_engine = AudioEngine(config)
    visual_engine = VisualEngine(
        config,
        prompt_refiner=director.refine_visual_prompt,
    )
    editor = Editor(config)

    # Variables to track state
    script = None
    voiceover_paths = []
    actual_scene_durations = []
    video_scene_durations = []
    voice_path = None
    voice_segments = []
    bgm_path = None
    sfx_segments = []
    image_paths = []
    final_audio_path = None
    processed_scenes = []

    try:
        # Step 1: Script Generation
        if from_step <= 1:
            logger.info("[STEP 1] Generating viral script with GPT-4o")
            script = director.generate_script()
            save_script_to_temp(config, script)
            logger.info(f"Script saved: {script.title}")
        else:
            logger.info("[STEP 1] Loading existing script from temp...")
            script = load_script_from_temp(config)
            logger.info(f"Script loaded: {script.title}")

        # Step 2: Voiceover Generation
        if from_step <= 2:
            logger.info("[STEP 2] Generating voiceovers with ElevenLabs")
            voiceover_paths = audio_engine.generate_all_voiceovers(script.scenes)
        else:
            logger.info("[STEP 2] Loading existing voiceovers...")
            for scene in script.scenes:
                vo_path = config.paths.temp / f"voice_scene_{scene.id}.mp3"
                if vo_path.exists():
                    voiceover_paths.append(vo_path)
                else:
                    raise FileNotFoundError(f"Voiceover not found: {vo_path}")
            logger.info(f"Loaded {len(voiceover_paths)} voiceovers")

        # Step 3: Duration Calculation
        if from_step <= 3:
            logger.info("[STEP 3] Calculating scene durations from voiceovers")
            actual_scene_durations = []
            for vo_path in voiceover_paths:
                vo_duration = audio_engine.get_audio_duration(vo_path)
                actual_scene_durations.append(vo_duration)

            logger.info(f"Scene durations (voice): {[f'{d:.1f}s' for d in actual_scene_durations]}")

            # Add 2s buffer to last scene
            ENDING_BUFFER = 2.0
            video_scene_durations = actual_scene_durations.copy()
            video_scene_durations[-1] += ENDING_BUFFER

            # Concatenate voiceovers
            voice_path, voice_segments = audio_engine.concatenate_voiceovers(
                voiceover_paths, actual_scene_durations
            )
        else:
            # Recalculate durations from existing voiceovers
            logger.info("[STEP 3] Recalculating durations from existing voiceovers...")
            actual_scene_durations = []
            for vo_path in voiceover_paths:
                vo_duration = audio_engine.get_audio_duration(vo_path)
                actual_scene_durations.append(vo_duration)

            ENDING_BUFFER = 2.0
            video_scene_durations = actual_scene_durations.copy()
            video_scene_durations[-1] += ENDING_BUFFER

            # Check for existing concatenated voice
            voice_concat_path = config.paths.temp / "voice_concatenated.wav"
            if voice_concat_path.exists():
                voice_path = voice_concat_path
                # Recalculate segments
                current_pos = 0
                voice_segments = []
                for duration in actual_scene_durations:
                    voice_segments.append((current_pos, int(current_pos + duration * 1000)))
                    current_pos += int(duration * 1000)
            else:
                voice_path, voice_segments = audio_engine.concatenate_voiceovers(
                    voiceover_paths, actual_scene_durations
                )

        # Calculate total durations
        voice_duration = audio_engine.get_audio_duration(voice_path)
        total_video_duration = sum(video_scene_durations)
        bgm_duration = int(total_video_duration) + 2

        # Step 4: BGM Generation
        if from_step <= 4:
            logger.info("[STEP 4] Generating AI background music with TangoFlux")
            bgm_prompt = director.enhance_bgm_prompt(script.bgm_mood)
            bgm_path = audio_engine.generate_bgm(bgm_prompt, duration=bgm_duration)
        else:
            logger.info("[STEP 4] Loading existing BGM...")
            bgm_path = config.paths.temp / "bgm_generated.wav"
            if not bgm_path.exists():
                raise FileNotFoundError(f"BGM not found: {bgm_path}")
            logger.info(f"BGM loaded: {bgm_path}")

        # Step 5: SFX Generation
        if from_step <= 5:
            logger.info("[STEP 5] Generating AI sound effects with TangoFlux")
            sfx_segments = audio_engine.generate_scene_sfx(
                script.scenes, actual_scene_durations
            )
            logger.info(f"Generated {len(sfx_segments)} dynamic SFX")
        else:
            logger.info("[STEP 5] Loading existing SFX...")
            current_position_ms = 0
            sfx_segments = []
            for scene, duration in zip(script.scenes, actual_scene_durations):
                if scene.sfx:
                    sfx_path = config.paths.temp / f"sfx_scene_{scene.id}.wav"
                    if sfx_path.exists():
                        sfx_position = current_position_ms + 200
                        sfx_segments.append((sfx_path, sfx_position))
                current_position_ms += int(duration * 1000)
            logger.info(f"Loaded {len(sfx_segments)} SFX")

        # Step 6: Visual Generation
        if from_step <= 6:
            logger.info("[STEP 6] Generating visuals with DALL-E 3")
            image_paths = visual_engine.generate_all_images(script.scenes)
        else:
            logger.info("[STEP 6] Loading existing images...")
            for scene in script.scenes:
                img_path = config.paths.temp / f"scene_{scene.id}.png"
                if img_path.exists():
                    image_paths.append(img_path)
                else:
                    raise FileNotFoundError(f"Image not found: {img_path}")
            logger.info(f"Loaded {len(image_paths)} images")

        # Step 7: Audio Mixing
        if from_step <= 7:
            logger.info("[STEP 7] Studio-grade audio mixing")
            final_audio_path = audio_engine.mix_audio(
                voice_path,
                bgm_path,
                sfx_segments=sfx_segments,
                apply_ending_fade=True,
                total_video_duration=total_video_duration,
            )
        else:
            logger.info("[STEP 7] Loading existing final audio...")
            final_audio_path = config.paths.temp / "final_audio.wav"
            if not final_audio_path.exists():
                raise FileNotFoundError(f"Final audio not found: {final_audio_path}")
            logger.info(f"Final audio loaded: {final_audio_path}")

        # Step 8: Ken Burns Effects
        if from_step <= 8:
            logger.info("[STEP 8] Applying Ken Burns effects and color grading")
            processed_scenes = []
            for i, (scene, image_path, duration) in enumerate(
                zip(script.scenes, image_paths, video_scene_durations)
            ):
                logger.info(f"Processing scene {scene.id} ({duration:.1f}s)")
                frames = visual_engine.process_scene(
                    image_path,
                    scene.id,
                    duration,
                    config.video.fps,
                )
                processed_scenes.append((frames, duration))
        else:
            # Ken Burns must be reprocessed - can't easily cache frame generators
            logger.info("[STEP 8] Reprocessing Ken Burns effects...")
            processed_scenes = []
            for i, (scene, image_path, duration) in enumerate(
                zip(script.scenes, image_paths, video_scene_durations)
            ):
                logger.info(f"Processing scene {scene.id} ({duration:.1f}s)")
                frames = visual_engine.process_scene(
                    image_path,
                    scene.id,
                    duration,
                    config.video.fps,
                )
                processed_scenes.append((frames, duration))

        # Step 9: Final Rendering
        logger.info("[STEP 9] Compositing and rendering final video")
        temp_video_path = editor.render_final_video(
            processed_scenes,
            final_audio_path,
            voice_path,
        )

        # Get output paths based on YouTube title
        yt_title = script.youtube_metadata.title if script.youtube_metadata else script.title
        video_path, metadata_path = get_output_path_for_video(config, yt_title)

        # Move video to output directory
        shutil.move(str(temp_video_path), str(video_path))

        # Save YouTube metadata
        from main import Chronos
        chronos = Chronos(config)
        chronos._save_youtube_metadata(script, video_path, metadata_path)

        # Complete
        elapsed = datetime.now() - start_time
        logger.info("=" * 60)
        logger.info("PIPELINE RESUME COMPLETE")
        logger.info(f"Video: {video_path}")
        logger.info(f"Metadata: {metadata_path}")
        logger.info(f"Duration: {format_duration(elapsed.total_seconds())}")
        logger.info("=" * 60)

        return video_path, metadata_path

    except Exception as e:
        logger.error(f"Pipeline resume failed: {e}")
        logger.exception("Full traceback:")
        raise


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Resume Chronos pipeline from any step",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/resume_pipeline.py                    # Auto-detect and show status
  python src/resume_pipeline.py --from-step 4     # Resume from step 4 (BGM)
  python src/resume_pipeline.py --from-step 7     # Resume from audio mixing
  python src/resume_pipeline.py --list-steps      # List all pipeline steps
  python src/resume_pipeline.py --status          # Show temp file status
        """,
    )

    parser.add_argument(
        "--from-step",
        type=int,
        choices=range(1, 10),
        help="Step number to resume from (1-9)",
    )

    parser.add_argument(
        "--list-steps",
        action="store_true",
        help="List all pipeline steps",
    )

    parser.add_argument(
        "--status",
        action="store_true",
        help="Show status of temp files",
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

    # Handle info commands
    if args.list_steps:
        list_steps()
        return

    # Load config
    config = load_config()

    if args.status or args.from_step is None:
        check_temp_status(config)
        if args.from_step is None:
            return

    # Resume pipeline
    try:
        video_path, metadata_path = resume_pipeline(config, from_step=args.from_step)
        print(f"\n✓ Video saved to: {video_path}")
        print(f"✓ Metadata saved to: {metadata_path}")
    except FileNotFoundError as e:
        print(f"\n❌ Error: {e}")
        print("Run 'python src/resume_pipeline.py --status' to check temp files")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
