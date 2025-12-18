#!/usr/bin/env python3
"""
Test script for video compositing using existing temp files.
This allows testing the video rendering without regenerating all assets.
"""

import sys
import os
from pathlib import Path

# Suppress tokenizer warnings
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

import numpy as np
from PIL import Image
from moviepy.editor import ImageSequenceClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips

from utils import load_config, setup_logging, get_logger
from editor import Editor

# Setup
setup_logging()
logger = get_logger()
config = load_config()

# Paths
TEMP_DIR = Path(__file__).parent / "temp"
SCENE_IMAGES = sorted(TEMP_DIR.glob("scene_*.png"))
AUDIO_PATH = TEMP_DIR / "final_audio.wav"
VOICE_PATH = TEMP_DIR / "voice_concatenated.wav"
OUTPUT_PATH = TEMP_DIR / "test_output.mp4"

print(f"Found {len(SCENE_IMAGES)} scene images")
print(f"Audio exists: {AUDIO_PATH.exists()}")
print(f"Voice exists: {VOICE_PATH.exists()}")


def ensure_rgb(image_path: Path) -> np.ndarray:
    """Load image and ensure it's RGB (3 channels)."""
    img = Image.open(image_path)
    print(f"  {image_path.name}: mode={img.mode}, size={img.size}")

    if img.mode == 'RGBA':
        # Convert RGBA to RGB with black background
        background = Image.new('RGB', img.size, (0, 0, 0))
        background.paste(img, mask=img.split()[3])
        img = background
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    arr = np.array(img)
    print(f"    -> converted shape: {arr.shape}")
    return arr


def apply_ken_burns(img_array: np.ndarray, duration: float, fps: int,
                    target_width: int, target_height: int) -> list[np.ndarray]:
    """Apply simple zoom-in Ken Burns effect."""
    num_frames = int(duration * fps)
    frames = []

    orig_height, orig_width = img_array.shape[:2]
    zoom_start = 1.0
    zoom_end = 1.1

    for frame_idx in range(num_frames):
        progress = frame_idx / max(num_frames - 1, 1)
        zoom = zoom_start + (zoom_end - zoom_start) * progress

        # Calculate crop
        crop_width = int(orig_width / zoom)
        crop_height = int(orig_height / zoom)
        crop_x = (orig_width - crop_width) // 2
        crop_y = (orig_height - crop_height) // 2

        # Crop and resize
        cropped = img_array[crop_y:crop_y + crop_height, crop_x:crop_x + crop_width]
        cropped_pil = Image.fromarray(cropped)
        resized = cropped_pil.resize((target_width, target_height), Image.Resampling.LANCZOS)

        frame = np.array(resized)

        # Verify shape
        if frame.shape != (target_height, target_width, 3):
            print(f"WARNING: Frame shape mismatch: {frame.shape}")

        frames.append(frame)

    return frames


def main():
    print("\n" + "="*60)
    print("VIDEO COMPOSITE TEST (with voiceover-synced scenes)")
    print("="*60)

    # Use the Editor and VisualEngine classes
    editor = Editor(config)
    from visual_engine import VisualEngine
    visual_engine = VisualEngine(config)
    from audio_engine import AudioEngine
    audio_engine = AudioEngine(config)

    # Check all images first
    print("\nChecking image formats...")
    for img_path in SCENE_IMAGES:
        ensure_rgb(img_path)

    # Get voice files
    voice_files = sorted(TEMP_DIR.glob("voice_scene_*.mp3"))
    print(f"\nFound {len(voice_files)} voice files")

    # Calculate actual scene durations from voiceovers
    scene_durations = []
    for vo_path in voice_files:
        vo_duration = audio_engine.get_audio_duration(vo_path)
        # Add small buffer (0.5s) for pacing between scenes
        scene_durations.append(vo_duration + 0.5)
        print(f"  {vo_path.name}: {vo_duration:.2f}s -> scene: {vo_duration + 0.5:.2f}s")

    fps = 30
    target_width = 1080
    target_height = 1920

    print(f"\nProcessing {len(SCENE_IMAGES)} scenes with voiceover-synced durations...")
    processed_scenes = []

    for i, (img_path, duration) in enumerate(zip(SCENE_IMAGES, scene_durations)):
        print(f"\nScene {i+1}: {img_path.name}, duration={duration:.2f}s")

        # Use VisualEngine's smooth Ken Burns effect
        effect_types = ["zoom_in", "zoom_out", "pan_left", "pan_right"]
        effect_type = effect_types[i % len(effect_types)]

        frames = visual_engine.apply_ken_burns(img_path, duration, fps, effect_type)
        print(f"  Generated {len(frames)} frames with {effect_type} effect")

        # Verify all frames are RGB
        for j, frame in enumerate(frames):
            if frame.shape[2] != 3:
                print(f"  ERROR: Frame {j} has {frame.shape[2]} channels!")
                return

        processed_scenes.append((frames, duration))
        print(f"  Scene processed")

    # Use editor's render method (includes captions, vignette, etc.)
    print("\nRendering final video with Editor (includes captions)...")
    try:
        output_path = editor.render_final_video(
            processed_scenes,
            AUDIO_PATH,
            VOICE_PATH,
        )
        print("\n" + "="*60)
        print("SUCCESS!")
        print(f"Output: {output_path}")
        print("="*60)
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
        return


if __name__ == "__main__":
    main()
