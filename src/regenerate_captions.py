#!/usr/bin/env python3
"""
Caption Regeneration Script
============================
Regenerates captions for existing videos using forced alignment and smart breaking.

This is a simplified script that:
1. Loads existing script from metadata
2. Loads existing audio files
3. Generates smart captions with forced alignment
4. Saves new caption files

Full video regeneration would require integrating with the Editor class.

Usage:
    python src/regenerate_captions.py --video-id "24 Dec 2025"
"""

import sys
import json
import argparse
from pathlib import Path

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import setup_logging, get_logger
from text_normalizer import normalize_for_tts
from caption_generator import generate_captions, captions_to_srt, load_whisper_model


def regenerate_captions_for_video(video_id: str):
    """
    Regenerate captions for an existing video.

    Args:
        video_id: Video ID (folder name in output/)
    """
    logger = get_logger()

    logger.info("=" * 80)
    logger.info(f"REGENERATING CAPTIONS: {video_id}")
    logger.info("=" * 80)

    # Step 1: Load metadata
    video_dir = Path(f"output/{video_id}")

    if not video_dir.exists():
        logger.error(f"Video directory not found: {video_dir}")
        logger.error(f"Available videos: {', '.join([d.name for d in Path('output').iterdir() if d.is_dir()])}")
        return False

    # Find the JSON metadata file (named after video title)
    json_files = list(video_dir.glob("*.json"))

    if not json_files:
        logger.error(f"No metadata JSON found in: {video_dir}")
        return False

    metadata_path = json_files[0]  # Use first JSON file
    logger.info(f"Using metadata: {metadata_path.name}")

    logger.info(f"\n[STEP 1] Loading metadata...")
    with open(metadata_path, 'r') as f:
        metadata = json.load(f)

    scenes = metadata.get('scenes', [])
    logger.info(f"✓ Loaded {len(scenes)} scenes")

    # Step 2: Check if audio files exist
    logger.info(f"\n[STEP 2] Checking audio files...")
    # Audio files are directly in temp/, not in subdirectories
    temp_dir = Path("temp")

    if not temp_dir.exists():
        logger.error(f"Temp directory not found: {temp_dir}")
        logger.error(f"Cannot regenerate captions without temp files.")
        return False

    missing_audio = []
    for scene in scenes:
        scene_id = scene['id']
        audio_path = temp_dir / f"voice_scene_{scene_id}.mp3"
        if not audio_path.exists():
            missing_audio.append(f"voice_scene_{scene_id}.mp3")

    if missing_audio:
        logger.error(f"Missing audio files: {', '.join(missing_audio)}")
        return False

    logger.info(f"✓ All {len(scenes)} audio files found")

    # Step 3: Load Whisper model
    logger.info(f"\n[STEP 3] Loading Whisper model...")
    model = load_whisper_model("base")
    logger.info("✓ Whisper model loaded")

    # Step 4: Generate captions for each scene
    logger.info(f"\n[STEP 4] Generating smart captions...")
    # Save captions to output directory (not temp - we don't want to modify temp)
    captions_dir = video_dir / "captions"
    captions_dir.mkdir(parents=True, exist_ok=True)

    for scene in scenes:
        scene_id = scene['id']
        audio_path = temp_dir / f"voice_scene_{scene_id}.mp3"

        # Normalize voiceover text for TTS (should match what was used for generation)
        original_vo = scene.get('voiceover', '')
        normalized_vo = normalize_for_tts(original_vo)

        logger.info(f"\n  Scene {scene_id}:")
        logger.info(f"    Audio: {audio_path.name}")
        logger.info(f"    Text: {normalized_vo[:60]}...")

        try:
            # Generate captions
            captions = generate_captions(
                audio_path=str(audio_path),
                script_text=normalized_vo,
                max_chars_per_line=40,
                model=model
            )

            # Save as SRT
            srt_path = captions_dir / f"scene_{scene_id}.srt"
            captions_to_srt(captions, str(srt_path))

            logger.info(f"    ✓ Generated {len(captions)} caption segments → {srt_path.name}")

        except Exception as e:
            logger.error(f"    ✗ Failed: {e}")
            return False

    # Success
    logger.info("\n" + "=" * 80)
    logger.info("✓ CAPTION REGENERATION COMPLETE")
    logger.info("=" * 80)
    logger.info(f"Captions saved to: {captions_dir}")
    logger.info(f"\nTo use these captions:")
    logger.info(f"1. Captions are in SRT format (standard subtitle format)")
    logger.info(f"2. Import them into your video editor")
    logger.info(f"3. Or integrate with Editor class for automatic rendering")
    logger.info("=" * 80 + "\n")

    return True


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Regenerate captions for existing videos"
    )
    parser.add_argument(
        '--video-id',
        required=True,
        help='Video ID (folder name in output/)'
    )

    args = parser.parse_args()

    # Setup
    setup_logging()

    # Run regeneration
    success = regenerate_captions_for_video(args.video_id)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
