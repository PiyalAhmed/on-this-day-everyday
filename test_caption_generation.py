#!/usr/bin/env python3
"""
Test Caption Generation
=======================
Tests caption generation using existing audio files and script.
Helps diagnose timing and alignment issues.

Usage:
    python test_caption_generation.py
"""

import sys
import json
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from caption_generator import generate_captions, load_whisper_model
from utils import setup_logging, get_logger


def test_captions():
    """Test caption generation for the current video."""
    setup_logging()
    logger = get_logger()

    logger.info("=" * 80)
    logger.info("TESTING CAPTION GENERATION")
    logger.info("=" * 80)

    # Load script
    script_path = Path("temp/script.json")
    if not script_path.exists():
        logger.error(f"Script not found: {script_path}")
        return False

    with open(script_path, 'r') as f:
        script_data = json.load(f)

    scenes = script_data.get('scenes', [])
    logger.info(f"\nLoaded {len(scenes)} scenes from script")

    # Load Whisper model
    logger.info("\nLoading Whisper model...")
    model = load_whisper_model("base")
    logger.info("✓ Model loaded")

    # Test each scene
    temp_dir = Path("temp")

    for scene in scenes:
        scene_id = scene['id']
        voiceover = scene['voiceover']

        # Check if audio exists
        audio_path = temp_dir / f"voice_scene_{scene_id}.mp3"
        if not audio_path.exists():
            logger.warning(f"\n⚠ Scene {scene_id}: Audio not found - {audio_path}")
            continue

        logger.info(f"\n" + "-" * 80)
        logger.info(f"SCENE {scene_id}")
        logger.info(f"Audio: {audio_path.name}")
        logger.info(f"Script text ({len(voiceover)} chars):")
        logger.info(f"  {voiceover}")

        try:
            # Generate captions
            captions = generate_captions(
                audio_path=str(audio_path),
                script_text=voiceover,
                max_chars_per_line=40,
                model=model
            )

            logger.info(f"\n✓ Generated {len(captions)} caption segments:")

            # Display captions with timing
            for i, caption in enumerate(captions, 1):
                duration = caption.end - caption.start
                logger.info(
                    f"  [{i:2d}] {caption.start:6.2f}s - {caption.end:6.2f}s "
                    f"({duration:4.2f}s) | {caption.text}"
                )

            # Check for timing issues
            total_duration = captions[-1].end if captions else 0
            logger.info(f"\nTotal caption duration: {total_duration:.2f}s")

            # Get actual audio duration
            import soundfile as sf
            audio_data, sample_rate = sf.read(str(audio_path))
            audio_duration = len(audio_data) / sample_rate
            logger.info(f"Actual audio duration: {audio_duration:.2f}s")

            if abs(total_duration - audio_duration) > 0.5:
                logger.warning(
                    f"⚠ Timing mismatch: {abs(total_duration - audio_duration):.2f}s difference"
                )

        except Exception as e:
            logger.error(f"✗ Caption generation failed: {e}")
            import traceback
            traceback.print_exc()
            continue

    logger.info("\n" + "=" * 80)
    logger.info("TEST COMPLETE")
    logger.info("=" * 80)

    return True


if __name__ == "__main__":
    success = test_captions()
    sys.exit(0 if success else 1)
