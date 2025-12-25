#!/usr/bin/env python3
"""
Video Regeneration Script
==========================
Regenerates videos using existing images with optimized captions and audio.

This script:
1. Loads existing script and images from a previous generation
2. Regenerates voiceovers with normalized (TTS-friendly) script
3. Optionally regenerates SFX with updated prompts
4. Generates smart captions using forced alignment
5. Renders final video with all improvements

Use cases:
- Fix caption issues without regenerating expensive images
- Update voiceover with normalized text
- Improve audio quality without visual changes
- A/B test different caption styles

Usage:
    # Basic regeneration (reuse images, regenerate voice + captions)
    python src/regenerate_video.py --video-id VIDEO_ID

    # Regenerate with new SFX
    python src/regenerate_video.py --video-id VIDEO_ID --regenerate-sfx

    # Use existing voice files (only regenerate captions)
    python src/regenerate_video.py --video-id VIDEO_ID --reuse-voice
"""

import sys
import json
import argparse
from pathlib import Path
from typing import Optional, List

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import load_config, setup_logging, get_logger
from text_normalizer import normalize_for_tts
from caption_generator import generate_captions, captions_to_srt, load_whisper_model
from editor import Editor
from audio_engine import AudioEngine
from director import Script, Scene


class VideoRegenerator:
    """Regenerates videos using existing assets with improvements."""

    def __init__(self, config: dict):
        self.config = config
        self.logger = get_logger()
        self.audio_engine = AudioEngine(config)
        self.editor = Editor(config)
        self.whisper_model = None

    def load_existing_script(self, video_id: str) -> Optional[Script]:
        """
        Load script from previous generation.

        Args:
            video_id: Video ID (timestamp format)

        Returns:
            Script object or None if not found
        """
        metadata_path = Path(f"output/{video_id}/youtube_metadata.json")

        if not metadata_path.exists():
            self.logger.error(f"Metadata not found: {metadata_path}")
            return None

        try:
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)

            # Reconstruct Script from metadata
            scenes = []
            for scene_data in metadata.get('scenes', []):
                # Normalize voiceover text for TTS
                original_vo = scene_data.get('voiceover', '')
                normalized_vo = normalize_for_tts(original_vo)

                scene = Scene(
                    id=scene_data['id'],
                    voiceover=normalized_vo,  # Use normalized text
                    visual_prompt=scene_data.get('visual_prompt', ''),
                    duration=scene_data.get('duration', 5),
                    sfx=scene_data.get('sfx'),
                    sfx_prompt=scene_data.get('sfx_prompt', ''),
                    actual_duration=scene_data.get('actual_duration')
                )
                scenes.append(scene)

            script = Script(
                title=metadata.get('script_title', 'Untitled'),
                topic=metadata.get('script_topic', ''),
                scenes=scenes,
                bgm_mood=metadata.get('bgm_mood', 'cinematic dramatic'),
                bgm_prompt=metadata.get('bgm_prompt', ''),
                source_url=metadata.get('source_url', ''),
                source_title=metadata.get('source_title', ''),
                youtube_metadata=None  # Will be recreated
            )

            self.logger.info(f"✓ Loaded script: {script.title}")
            self.logger.info(f"  Scenes: {len(script.scenes)}")
            self.logger.info(f"  Normalized all voiceovers for TTS")

            return script

        except Exception as e:
            self.logger.error(f"Failed to load script: {e}")
            return None

    def verify_images_exist(self, video_id: str, scene_count: int) -> bool:
        """
        Verify all required images exist.

        Args:
            video_id: Video ID
            scene_count: Expected number of scenes

        Returns:
            True if all images found
        """
        images_dir = Path(f"temp/{video_id}/images")

        if not images_dir.exists():
            self.logger.error(f"Images directory not found: {images_dir}")
            return False

        missing = []
        for i in range(1, scene_count + 1):
            image_path = images_dir / f"scene_{i}.png"
            if not image_path.exists():
                missing.append(f"scene_{i}.png")

        if missing:
            self.logger.error(f"Missing images: {', '.join(missing)}")
            return False

        self.logger.info(f"✓ All {scene_count} images found")
        return True

    def regenerate_voiceovers(
        self,
        script: Script,
        video_id: str,
        reuse_existing: bool = False
    ) -> bool:
        """
        Regenerate voiceovers with normalized script.

        Args:
            script: VideoScript with normalized text
            video_id: Video ID
            reuse_existing: If True, reuse existing voice files

        Returns:
            True if successful
        """
        voice_dir = Path(f"temp/{video_id}/audio")
        voice_dir.mkdir(parents=True, exist_ok=True)

        if reuse_existing:
            # Check if existing voice files are present
            existing = all(
                (voice_dir / f"scene_{scene.id}.mp3").exists()
                for scene in script.scenes
            )
            if existing:
                self.logger.info("✓ Reusing existing voice files")
                return True
            else:
                self.logger.warning("Existing voice files not found, regenerating...")

        self.logger.info("Generating voiceovers with normalized text...")

        try:
            for scene in script.scenes:
                output_path = voice_dir / f"scene_{scene.id}.mp3"

                # Generate voice with normalized text
                self.audio_engine.generate_voiceover(
                    text=scene.voiceover,  # Already normalized
                    output_path=str(output_path)
                )

                # Calculate actual duration
                import soundfile as sf
                audio_data, sample_rate = sf.read(str(output_path))
                scene.actual_duration = len(audio_data) / sample_rate

                self.logger.info(
                    f"  ✓ Scene {scene.id}: {scene.actual_duration:.2f}s"
                )

            # Update total duration
            script.total_duration = sum(
                s.actual_duration for s in script.scenes
                if s.actual_duration
            )

            self.logger.info(f"✓ All voiceovers generated: {script.total_duration:.2f}s total")
            return True

        except Exception as e:
            self.logger.error(f"Voiceover generation failed: {e}")
            return False

    def regenerate_sfx(
        self,
        script: Script,
        video_id: str,
        reuse_existing: bool = True
    ) -> bool:
        """
        Regenerate sound effects.

        Args:
            script: VideoScript
            video_id: Video ID
            reuse_existing: If True, reuse existing SFX files

        Returns:
            True if successful
        """
        sfx_dir = Path(f"temp/{video_id}/sfx")
        sfx_dir.mkdir(parents=True, exist_ok=True)

        if reuse_existing:
            self.logger.info("✓ Reusing existing SFX files")
            return True

        self.logger.info("Regenerating sound effects...")

        try:
            for scene in script.scenes:
                if scene.sfx and scene.sfx_prompt:
                    output_path = sfx_dir / f"scene_{scene.id}_sfx.wav"

                    self.audio_engine.generate_sfx(
                        prompt=scene.sfx_prompt,
                        duration=scene.actual_duration or scene.duration,
                        scene_id=scene.id
                    )

                    self.logger.info(f"  ✓ Scene {scene.id}: {scene.sfx}")

            self.logger.info("✓ All SFX regenerated")
            return True

        except Exception as e:
            self.logger.error(f"SFX generation failed: {e}")
            return False

    def generate_smart_captions(
        self,
        script: Script,
        video_id: str
    ) -> bool:
        """
        Generate smart captions for all scenes using forced alignment.

        Args:
            script: VideoScript
            video_id: Video ID

        Returns:
            True if successful
        """
        self.logger.info("Generating smart captions with forced alignment...")

        # Load Whisper model once
        if self.whisper_model is None:
            self.logger.info("Loading Whisper model...")
            self.whisper_model = load_whisper_model("base")

        captions_dir = Path(f"temp/{video_id}/captions")
        captions_dir.mkdir(parents=True, exist_ok=True)

        try:
            for scene in script.scenes:
                audio_path = f"temp/{video_id}/audio/scene_{scene.id}.mp3"

                # Generate captions for this scene
                captions = generate_captions(
                    audio_path=audio_path,
                    script_text=scene.voiceover,
                    max_chars_per_line=40,
                    model=self.whisper_model
                )

                # Save as SRT
                srt_path = captions_dir / f"scene_{scene.id}.srt"
                captions_to_srt(captions, str(srt_path))

                self.logger.info(
                    f"  ✓ Scene {scene.id}: {len(captions)} caption segments"
                )

            self.logger.info("✓ All captions generated")
            return True

        except Exception as e:
            self.logger.error(f"Caption generation failed: {e}")
            return False

    def render_video(self, script: Script, video_id: str) -> Optional[str]:
        """
        Render final video with all assets.

        Args:
            script: VideoScript
            video_id: Video ID

        Returns:
            Path to rendered video or None if failed
        """
        self.logger.info("Rendering final video...")

        try:
            output_path = f"output/{video_id}/regenerated_video.mp4"

            # Prepare scene data for renderer
            scenes_data = []
            for scene in script.scenes:
                scenes_data.append({
                    'image': f"temp/{video_id}/images/scene_{scene.id}.png",
                    'audio': f"temp/{video_id}/audio/scene_{scene.id}.mp3",
                    'captions': f"temp/{video_id}/captions/scene_{scene.id}.srt",
                    'sfx': f"temp/{video_id}/sfx/scene_{scene.id}_sfx.wav" if scene.sfx else None,
                    'duration': scene.actual_duration or scene.duration
                })

            # Render video
            self.video_renderer.render(
                scenes=scenes_data,
                bgm_path=f"temp/{video_id}/bgm.wav",
                output_path=output_path
            )

            self.logger.info(f"✓ Video rendered: {output_path}")
            return output_path

        except Exception as e:
            self.logger.error(f"Video rendering failed: {e}")
            return None

    def regenerate(
        self,
        video_id: str,
        regenerate_voice: bool = True,
        regenerate_sfx: bool = False,
        reuse_voice: bool = False
    ) -> bool:
        """
        Main regeneration workflow.

        Args:
            video_id: Video ID to regenerate
            regenerate_voice: If True, regenerate voiceovers
            regenerate_sfx: If True, regenerate SFX
            reuse_voice: If True, reuse existing voice files

        Returns:
            True if successful
        """
        self.logger.info("=" * 80)
        self.logger.info(f"REGENERATING VIDEO: {video_id}")
        self.logger.info("=" * 80)

        # Step 1: Load existing script
        self.logger.info("\n[STEP 1] Loading existing script...")
        script = self.load_existing_script(video_id)
        if not script:
            return False

        # Step 2: Verify images exist
        self.logger.info("\n[STEP 2] Verifying images...")
        if not self.verify_images_exist(video_id, len(script.scenes)):
            return False

        # Step 3: Regenerate voiceovers (with normalized text)
        if regenerate_voice and not reuse_voice:
            self.logger.info("\n[STEP 3] Regenerating voiceovers...")
            if not self.regenerate_voiceovers(script, video_id):
                return False
        else:
            self.logger.info("\n[STEP 3] Skipping voiceover regeneration...")

        # Step 4: Regenerate SFX (optional)
        self.logger.info("\n[STEP 4] Handling SFX...")
        if not self.regenerate_sfx(script, video_id, reuse_existing=not regenerate_sfx):
            return False

        # Step 5: Generate smart captions
        self.logger.info("\n[STEP 5] Generating smart captions...")
        if not self.generate_smart_captions(script, video_id):
            return False

        # Step 6: Render final video
        self.logger.info("\n[STEP 6] Rendering video...")
        output_path = self.render_video(script, video_id)
        if not output_path:
            return False

        # Success
        self.logger.info("\n" + "=" * 80)
        self.logger.info("✓ VIDEO REGENERATION COMPLETE")
        self.logger.info("=" * 80)
        self.logger.info(f"Output: {output_path}")
        self.logger.info(f"Duration: {script.total_duration:.2f}s")
        self.logger.info("\nImprovements applied:")
        self.logger.info("  ✓ TTS-friendly text normalization")
        self.logger.info("  ✓ Smart caption breaking (keyword-aware)")
        self.logger.info("  ✓ No punctuation in captions")
        self.logger.info("  ✓ Forced alignment (accurate timestamps)")
        self.logger.info("=" * 80 + "\n")

        return True


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Regenerate videos with improved captions and audio"
    )
    parser.add_argument(
        '--video-id',
        required=True,
        help='Video ID to regenerate (timestamp format)'
    )
    parser.add_argument(
        '--regenerate-sfx',
        action='store_true',
        help='Regenerate SFX (default: reuse existing)'
    )
    parser.add_argument(
        '--reuse-voice',
        action='store_true',
        help='Reuse existing voice files (default: regenerate with normalized text)'
    )
    parser.add_argument(
        '--skip-voice',
        action='store_true',
        help='Skip voice regeneration entirely (only captions)'
    )

    args = parser.parse_args()

    # Setup
    setup_logging()
    config = load_config()

    # Run regeneration
    regenerator = VideoRegenerator(config)
    success = regenerator.regenerate(
        video_id=args.video_id,
        regenerate_voice=not args.skip_voice,
        regenerate_sfx=args.regenerate_sfx,
        reuse_voice=args.reuse_voice
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
