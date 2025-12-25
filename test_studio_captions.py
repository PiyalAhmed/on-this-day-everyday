#!/usr/bin/env python3
"""Test studio caption generation."""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from studio_caption_generator import generate_captions, load_whisper_model
from utils import setup_logging, get_logger


def test():
    setup_logging()
    logger = get_logger()

    logger.info("=" * 80)
    logger.info("TESTING STUDIO CAPTION GENERATION (Whisper + Deduplication)")
    logger.info("=" * 80)

    # Load script
    script_path = Path("temp/script.json")
    with open(script_path, 'r') as f:
        script_data = json.load(f)

    scenes = script_data.get('scenes', [])
    temp_dir = Path("temp")

    # Load Whisper model once
    logger.info("\nLoading Whisper model...")
    model = load_whisper_model("base")
    logger.info("✓ Model loaded")

    # Test first 3 scenes
    for scene in scenes[:3]:
        scene_id = scene['id']
        voiceover = scene['voiceover']
        audio_path = temp_dir / f"voice_scene_{scene_id}.mp3"

        if not audio_path.exists():
            continue

        logger.info(f"\n" + "-" * 80)
        logger.info(f"SCENE {scene_id}")
        logger.info(f"Script: {voiceover}")

        try:
            captions = generate_captions(
                audio_path=str(audio_path),
                script_text=voiceover,
                max_chars_per_line=40,
                model=model
            )

            logger.info(f"\n✓ Generated {len(captions)} captions:")
            for i, caption in enumerate(captions, 1):
                duration = caption.end - caption.start
                logger.info(
                    f"  [{i:2d}] {caption.start:6.2f}s - {caption.end:6.2f}s "
                    f"({duration:4.2f}s) | {caption.text}"
                )

            # Check for overlaps and duplicates
            has_issues = False
            for i in range(len(captions) - 1):
                if captions[i].end > captions[i+1].start:
                    logger.error(
                        f"⚠ OVERLAP: Caption {i+1} ends at {captions[i].end:.2f}s "
                        f"but {i+2} starts at {captions[i+1].start:.2f}s"
                    )
                    has_issues = True

            # Check for duplicate timestamps
            timestamps = [(c.start, c.end) for c in captions]
            if len(timestamps) != len(set(timestamps)):
                logger.error("⚠ DUPLICATE TIMESTAMPS FOUND")
                has_issues = True

            if not has_issues:
                logger.info("  ✓ No overlaps or duplicates")

        except Exception as e:
            logger.error(f"✗ Failed: {e}")
            import traceback
            traceback.print_exc()

    logger.info("\n" + "=" * 80)


if __name__ == "__main__":
    test()
