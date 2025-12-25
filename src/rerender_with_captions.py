#!/usr/bin/env python3
"""
Re-render Video with Smart Captions
====================================
Re-renders an existing video using all existing assets (images, audio, SFX, BGM)
but with NEW smart captions generated from the script.

This script:
1. Loads existing metadata and assets from temp/
2. Generates smart captions from script text
3. Re-renders the video with the new captions
4. Saves to output directory

IMPORTANT: Does NOT regenerate images, audio, SFX, or BGM - uses existing files!

Usage:
    python src/rerender_with_captions.py --video-id "24 Dec 2025"
"""

import sys
import json
import argparse
from pathlib import Path

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import load_config, setup_logging, get_logger
from text_normalizer import normalize_for_tts
from caption_generator import generate_captions, load_whisper_model
from editor import Editor, CaptionWord
from audio_engine import AudioEngine
import numpy as np
from PIL import Image


def rerender_video_with_captions(video_id: str):
    """
    Re-render video with smart captions using existing assets.

    Args:
        video_id: Video ID (folder name in output/)
    """
    logger = get_logger()
    config = load_config()

    logger.info("=" * 80)
    logger.info(f"RE-RENDERING VIDEO WITH CAPTIONS: {video_id}")
    logger.info("=" * 80)

    # Step 1: Load metadata
    video_dir = Path(f"output/{video_id}")

    if not video_dir.exists():
        logger.error(f"Video directory not found: {video_dir}")
        return False

    json_files = list(video_dir.glob("*.json"))
    if not json_files:
        logger.error(f"No metadata JSON found in: {video_dir}")
        return False

    metadata_path = json_files[0]
    logger.info(f"\n[STEP 1] Loading metadata from {metadata_path.name}")

    with open(metadata_path, 'r') as f:
        metadata = json.load(f)

    scenes = metadata.get('scenes', [])
    logger.info(f"✓ Loaded {len(scenes)} scenes")

    # Step 2: Check if temp assets exist
    temp_dir = Path("temp")
    logger.info(f"\n[STEP 2] Checking temp assets...")

    # Check images (REQUIRED)
    missing_files = []
    for i in range(1, len(scenes) + 1):
        if not (temp_dir / f"scene_{i}.png").exists():
            missing_files.append(f"scene_{i}.png")

    # Check BGM (REQUIRED)
    if not (temp_dir / "bgm_generated.wav").exists():
        missing_files.append("bgm_generated.wav")

    # Check SFX (optional but log if missing)
    sfx_files = []
    for i in range(1, len(scenes) + 1):
        sfx_path = temp_dir / f"sfx_scene_{i}.wav"
        if sfx_path.exists():
            sfx_files.append(sfx_path)

    if missing_files:
        logger.error(f"Missing required temp files: {', '.join(missing_files)}")
        logger.error("Cannot regenerate without images and BGM. Run main.py to generate a new video.")
        return False

    logger.info(f"✓ All required temp files found")
    logger.info(f"  Images: {len(scenes)}, BGM: 1, SFX: {len(sfx_files)}")

    # Step 3: Regenerate voices with normalized script
    logger.info(f"\n[STEP 3] Regenerating voices with normalized text...")

    audio_engine = AudioEngine(config)
    voice_paths = []
    actual_durations = []

    for scene in scenes:
        scene_id = scene['id']

        # Normalize voiceover text for TTS
        original_vo = scene.get('voiceover', '')
        normalized_vo = normalize_for_tts(original_vo)

        logger.info(f"  Scene {scene_id}:")
        logger.info(f"    Original: {original_vo[:50]}...")
        logger.info(f"    Normalized: {normalized_vo[:50]}...")

        # Generate voice with normalized text
        voice_path = audio_engine.generate_voiceover(
            text=normalized_vo,
            scene_id=scene_id
        )

        # Get actual duration
        duration = audio_engine.get_audio_duration(voice_path)
        actual_durations.append(duration)
        voice_paths.append(voice_path)

        logger.info(f"    ✓ Generated: {duration:.2f}s")

    logger.info(f"✓ Generated {len(voice_paths)} voiceovers with normalized text")
    total_voice_duration = sum(actual_durations)
    logger.info(f"  Total voice duration: {total_voice_duration:.2f}s")

    # Step 4: Generate smart captions with forced alignment
    logger.info(f"\n[STEP 4] Generating smart captions with forced alignment...")
    whisper_model = load_whisper_model("base")

    all_caption_words = []
    current_time_offset = 0.0

    for i, (scene, voice_path, duration) in enumerate(zip(scenes, voice_paths, actual_durations)):
        scene_id = scene['id']

        # Normalize voiceover text
        original_vo = scene.get('voiceover', '')
        normalized_vo = normalize_for_tts(original_vo)

        logger.info(f"  Scene {scene_id}: {normalized_vo[:50]}...")

        # Generate captions with forced alignment
        captions = generate_captions(
            audio_path=str(voice_path),  # Use NEW voice file
            script_text=normalized_vo,
            max_chars_per_line=40,
            model=whisper_model
        )

        # Use actual duration from voice generation
        scene_duration = duration

        # Convert to CaptionWord format
        for caption in captions:
            words_in_caption = caption.text.split()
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

        current_time_offset += scene_duration
        logger.info(f"    ✓ {len(captions)} caption segments")

    logger.info(f"✓ Generated {len(all_caption_words)} caption words")

    # Step 5: Concatenate voice and mix with BGM + SFX
    logger.info(f"\n[STEP 5] Mixing audio (voice + BGM + SFX)...")

    # Concatenate new voices
    voice_concatenated_path, voice_segments = audio_engine.concatenate_voiceovers(
        voice_paths, actual_durations
    )
    logger.info(f"  ✓ Voice concatenated: {voice_concatenated_path}")

    # Load BGM
    bgm_path = temp_dir / "bgm_generated.wav"

    # Prepare SFX segments (use existing SFX files with new timings)
    sfx_segments = []
    current_position_ms = 0
    for i, duration in enumerate(actual_durations):
        sfx_path = temp_dir / f"sfx_scene_{i+1}.wav"
        if sfx_path.exists():
            # Place SFX at start of scene with small offset
            sfx_position = current_position_ms + 200  # 200ms into scene
            sfx_segments.append((sfx_path, sfx_position))
        current_position_ms += int(duration * 1000)

    logger.info(f"  Using {len(sfx_segments)} SFX segments")

    # Mix all audio
    final_audio_path = audio_engine.mix_audio(
        voice_path=voice_concatenated_path,
        bgm_path=bgm_path,
        sfx_segments=sfx_segments,
        apply_ending_fade=True,
        total_video_duration=sum(actual_durations)
    )
    logger.info(f"  ✓ Final audio mixed: {final_audio_path}")

    # Step 6: Load images and prepare processed scenes
    logger.info(f"\n[STEP 6] Loading scene images...")

    processed_scenes = []
    for i, (scene, duration) in enumerate(zip(scenes, actual_durations)):
        scene_id = scene['id']
        image_path = temp_dir / f"scene_{scene_id}.png"

        # Load image
        img = Image.open(image_path)
        frame = np.array(img)

        # Create frame list (Editor expects list of frames)
        # We'll just use the same frame since images are static with Ken Burns in Editor
        frames = [frame]

        processed_scenes.append((frames, duration))
        logger.info(f"  Scene {scene_id}: {frame.shape}, {duration:.2f}s")

    logger.info(f"✓ Loaded {len(processed_scenes)} scenes")

    # Step 7: Initialize Editor and render
    logger.info(f"\n[STEP 7] Rendering video with new voice + captions...")

    editor = Editor(config)

    try:
        # Render video with pre-generated captions and NEW audio
        output_video_path = editor.render_final_video(
            processed_scenes=processed_scenes,
            audio_path=final_audio_path,  # NEW mixed audio
            voice_audio_path=voice_concatenated_path,  # NEW voice
            caption_words=all_caption_words  # NEW smart captions
        )

        logger.info(f"✓ Video rendered: {output_video_path}")

        # Step 8: Copy to output directory with new name
        output_filename = f"IMPROVED_{Path(output_video_path).name}"
        final_output_path = video_dir / output_filename

        import shutil
        shutil.copy(output_video_path, final_output_path)

        logger.info("\n" + "=" * 80)
        logger.info("✓ VIDEO REGENERATION COMPLETE")
        logger.info("=" * 80)
        logger.info(f"Output: {final_output_path}")
        logger.info(f"\nImprovements applied:")
        logger.info(f"  ✓ Regenerated voice with normalized text")
        logger.info(f"  ✓ Smart captions with forced alignment")
        logger.info(f"  ✓ All uppercase, no punctuation")
        logger.info(f"  ✓ Keyword-aware grouping")
        logger.info(f"  ✓ {len(all_caption_words)} caption words")
        logger.info(f"  ✓ Total duration: {total_voice_duration:.2f}s")
        logger.info("=" * 80 + "\n")

        return True

    except Exception as e:
        logger.error(f"Video rendering failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Re-render video with smart captions using existing assets"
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
    success = rerender_video_with_captions(args.video_id)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
