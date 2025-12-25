#!/usr/bin/env python3
"""
Regenerate Video with New Captions
===================================
Regenerates the video using existing audio, images, BGM, and SFX,
but with NEW simple captions (no Whisper alignment issues).

This script:
1. Uses existing final_audio.wav (already mixed voice + BGM + SFX)
2. Uses existing images
3. Generates NEW captions using simple word distribution
4. Re-renders video with new captions

NO REGENERATION of voice, BGM, SFX, or images - just captions!

Usage:
    python regenerate_with_new_captions.py
"""

import sys
import json
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from utils import load_config, setup_logging, get_logger
from simple_caption_generator import generate_captions
from editor import Editor, CaptionWord
import numpy as np
from PIL import Image
import soundfile as sf


def regenerate_with_new_captions():
    """Regenerate video with new captions only."""
    setup_logging()
    logger = get_logger()
    config = load_config()

    logger.info("=" * 80)
    logger.info("REGENERATING VIDEO WITH NEW CAPTIONS")
    logger.info("=" * 80)

    # Load script
    script_path = Path("temp/script.json")
    if not script_path.exists():
        logger.error(f"Script not found: {script_path}")
        return False

    with open(script_path, 'r') as f:
        script_data = json.load(f)

    scenes = script_data.get('scenes', [])
    logger.info(f"\n[STEP 1] Loaded {len(scenes)} scenes from script")

    # Check required files
    temp_dir = Path("temp")
    logger.info(f"\n[STEP 2] Checking required files...")

    # Check images
    missing = []
    for i in range(1, len(scenes) + 1):
        if not (temp_dir / f"scene_{i}.png").exists():
            missing.append(f"scene_{i}.png")

    # Check audio files
    for i in range(1, len(scenes) + 1):
        if not (temp_dir / f"voice_scene_{i}.mp3").exists():
            missing.append(f"voice_scene_{i}.mp3")

    if not (temp_dir / "voice_concatenated.wav").exists():
        missing.append("voice_concatenated.wav")

    if not (temp_dir / "final_audio.wav").exists():
        missing.append("final_audio.wav")

    if missing:
        logger.error(f"Missing files: {', '.join(missing)}")
        return False

    logger.info(f"✓ All required files found")

    # Generate NEW captions
    logger.info(f"\n[STEP 3] Generating NEW captions with simple distribution...")

    all_caption_words = []
    current_time_offset = 0.0

    for scene in scenes:
        scene_id = scene['id']
        voiceover = scene['voiceover']
        audio_path = temp_dir / f"voice_scene_{scene_id}.mp3"

        # Get audio duration
        audio_data, sample_rate = sf.read(str(audio_path))
        duration = len(audio_data) / sample_rate

        logger.info(f"  Scene {scene_id}: {voiceover[:50]}... ({duration:.2f}s)")

        # Generate captions using simple distribution
        captions = generate_captions(
            audio_path=str(audio_path),
            script_text=voiceover,
            max_chars_per_line=40
        )

        # Convert to CaptionWord format with global timestamps
        for caption in captions:
            words_in_caption = caption.text.split()
            if not words_in_caption:
                continue

            word_duration = (caption.end - caption.start) / len(words_in_caption)

            for i, word in enumerate(words_in_caption):
                word_start = current_time_offset + caption.start + (i * word_duration)
                word_end = word_start + word_duration

                caption_word = CaptionWord(
                    word=word,
                    start=word_start,
                    end=word_end
                )
                all_caption_words.append(caption_word)

        logger.info(f"    ✓ Generated {len(captions)} caption segments")
        current_time_offset += duration

    logger.info(f"\n✓ Total caption words: {len(all_caption_words)}")

    # Load images and prepare scenes
    logger.info(f"\n[STEP 4] Loading scene images...")

    processed_scenes = []
    for scene in scenes:
        scene_id = scene['id']
        image_path = temp_dir / f"scene_{scene_id}.png"

        # Get duration from audio
        audio_path = temp_dir / f"voice_scene_{scene_id}.mp3"
        audio_data, sample_rate = sf.read(str(audio_path))
        duration = len(audio_data) / sample_rate

        # Load image
        img = Image.open(image_path)
        frame = np.array(img)

        processed_scenes.append(([frame], duration))
        logger.info(f"  Scene {scene_id}: {frame.shape}, {duration:.2f}s")

    logger.info(f"✓ Loaded {len(processed_scenes)} scenes")

    # Render video with new captions
    logger.info(f"\n[STEP 5] Rendering video with NEW captions...")

    editor = Editor(config)

    try:
        output_video_path = editor.render_final_video(
            processed_scenes=processed_scenes,
            audio_path=temp_dir / "final_audio.wav",
            voice_audio_path=temp_dir / "voice_concatenated.wav",
            caption_words=all_caption_words  # NEW captions
        )

        logger.info(f"✓ Video rendered: {output_video_path}")

        # Success message
        logger.info("\n" + "=" * 80)
        logger.info("✓ VIDEO REGENERATION COMPLETE")
        logger.info("=" * 80)
        logger.info(f"Output: {output_video_path}")
        logger.info(f"\nChanges:")
        logger.info(f"  ✓ NEW captions with simple word distribution")
        logger.info(f"  ✓ No Whisper alignment issues")
        logger.info(f"  ✓ No overlapping timestamps")
        logger.info(f"  ✓ {len(all_caption_words)} caption words")
        logger.info(f"  ✓ All uppercase, no punctuation")
        logger.info(f"\nReused (no changes):")
        logger.info(f"  • Voice audio")
        logger.info(f"  • BGM")
        logger.info(f"  • SFX")
        logger.info(f"  • Images")
        logger.info("=" * 80 + "\n")

        return True

    except Exception as e:
        logger.error(f"Video rendering failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = regenerate_with_new_captions()
    sys.exit(0 if success else 1)
