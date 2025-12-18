"""
Chronos Audio Engine Module
===========================
Studio-grade audio generation and processing:
- TangoFlux for AI-generated BGM and dynamic SFX
- ElevenLabs for voice synthesis
- Professional audio mastering and normalization
- Dynamic ducking and smooth transitions
"""

import io
import os
import random
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np
import torch
import torchaudio
import scipy.io.wavfile as wav
from pydub import AudioSegment
from elevenlabs import ElevenLabs
from tenacity import retry, stop_after_attempt, wait_exponential

from utils import Config, get_logger, get_sfx_file, get_temp_path

# Enable MPS fallback for unsupported operations
os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"


def _patch_diffusers_for_mps():
    """
    Patch diffusers rope function to use float32 instead of float64 for MPS compatibility.
    MPS (Apple Silicon) doesn't support float64, but diffusers hardcodes it.
    """
    try:
        import diffusers.models.transformers.transformer_flux as flux_module

        original_rope = flux_module.rope

        def patched_rope(pos: torch.Tensor, dim: int, theta: int) -> torch.Tensor:
            assert dim % 2 == 0, "The dimension must be even."
            # Use float32 instead of float64 for MPS compatibility
            dtype = torch.float32 if pos.device.type == "mps" else torch.float64
            scale = torch.arange(0, dim, 2, dtype=dtype, device=pos.device) / dim
            omega = 1.0 / (theta**scale)

            batch_size, seq_length = pos.shape
            out = torch.einsum("...n,d->...nd", pos.to(dtype), omega)
            cos_out = torch.cos(out)
            sin_out = torch.sin(out)

            stacked_out = torch.stack([cos_out, -sin_out, sin_out, cos_out], dim=-1)
            out = stacked_out.view(batch_size, -1, dim // 2, 2, 2)
            return out.float()

        flux_module.rope = patched_rope
        return True
    except Exception:
        return False


# Apply the patch when module loads
_mps_patch_applied = _patch_diffusers_for_mps()


class ProgressMonitor:
    """
    Background thread that monitors and logs progress during long operations.
    """

    def __init__(self, logger, operation_name: str, expected_duration: int):
        self.logger = logger
        self.operation_name = operation_name
        self.expected_duration = expected_duration
        self.start_time = None
        self.is_running = False
        self._thread = None

    def start(self):
        """Start the progress monitor."""
        self.start_time = time.time()
        self.is_running = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()
        self.logger.info(f"{self.operation_name} started (expected ~{self.expected_duration}s)...")

    def stop(self):
        """Stop the progress monitor."""
        self.is_running = False
        if self._thread:
            self._thread.join(timeout=1)
        elapsed = time.time() - self.start_time if self.start_time else 0
        self.logger.info(f"{self.operation_name} completed in {elapsed:.1f}s")

    def _monitor_loop(self):
        """Background loop that logs progress."""
        last_log = 0
        while self.is_running:
            time.sleep(1)
            elapsed = time.time() - self.start_time

            # Log every 10 seconds
            if elapsed - last_log >= 10:
                progress_pct = min((elapsed / self.expected_duration) * 100, 99)
                remaining = max(self.expected_duration - elapsed, 0)

                self.logger.info(
                    f"{self.operation_name}: ~{progress_pct:.0f}% "
                    f"[{elapsed:.0f}s elapsed, ~{remaining:.0f}s remaining]"
                )
                last_log = elapsed


class TangoFluxEngine:
    """
    TangoFlux-based audio generation engine for BGM and SFX.

    TangoFlux generates high-quality 44.1kHz stereo audio up to 30s
    from text prompts. We use it for:
    - Background music generation with mood/style prompts
    - Dynamic SFX generation (no more static files)
    """

    def __init__(self, config: Config):
        self.config = config
        self.logger = get_logger()
        self._model = None

    def _load_model(self):
        """Lazy load TangoFlux model."""
        if self._model is not None:
            return

        self.logger.info("Loading TangoFlux model...")

        try:
            from tangoflux import TangoFluxInference

            # Device selection for TangoFlux
            # We've patched diffusers rope function to use float32 for MPS compatibility
            if torch.cuda.is_available():
                device = "cuda"
            elif torch.backends.mps.is_available():
                device = "mps"
                self.logger.info("Using MPS (Apple Silicon) with float64 patch applied")
            else:
                device = "cpu"

            self._model = TangoFluxInference(
                name="declare-lab/TangoFlux",
                device=device,
            )

            self.logger.info(f"TangoFlux loaded on {device}")

        except Exception as e:
            self.logger.error(f"Failed to load TangoFlux: {e}")
            raise

    def generate_audio(
        self,
        prompt: str,
        duration: float,
        steps: int = 50,
        output_path: Optional[Path] = None,
    ) -> Path:
        """
        Generate audio from a text prompt using TangoFlux.

        Args:
            prompt: Text description of the audio
            duration: Duration in seconds (max 30)
            steps: Number of inference steps (higher = better quality)
            output_path: Optional output path

        Returns:
            Path to generated audio file
        """
        self._load_model()

        # TangoFlux max duration is 30 seconds
        duration = max(1, min(30, duration))

        self.logger.info(f"Generating audio ({duration}s): '{prompt[:50]}...'")

        # Generate audio
        audio = self._model.generate(prompt, steps=steps, duration=duration)

        # Save to file
        if output_path is None:
            output_path = get_temp_path(self.config, "tangoflux_audio.wav")

        torchaudio.save(str(output_path), audio, 44100)

        self.logger.info(f"Audio generated: {output_path}")
        return output_path

    def generate_bgm(
        self,
        mood_prompt: str,
        duration: int,
        output_path: Optional[Path] = None,
    ) -> Path:
        """
        Generate background music from a mood description.

        Args:
            mood_prompt: Description of the music mood/style
            duration: Target duration in seconds

        Returns:
            Path to generated BGM (looped if needed to match duration)
        """
        self._load_model()

        # TangoFlux can generate up to 30 seconds
        # For longer durations, we generate 30s and loop with crossfade
        generation_duration = min(30, duration)

        # Enhance prompt for cinematic quality
        # IMPORTANT: Explicitly exclude vocals and screaming to avoid unwanted sounds
        enhanced_prompt = (
            f"{mood_prompt}, "
            "cinematic orchestral background music, "
            "professional studio recording, "
            "instrumental only, no vocals, no singing, no screaming, no human voices, "
            "high fidelity stereo, "
            "suitable for documentary narration"
        )

        self.logger.info(f"Generating BGM ({generation_duration}s): '{mood_prompt[:40]}...'")

        # Generate base audio
        audio = self._model.generate(enhanced_prompt, steps=50, duration=generation_duration)

        # Save initial generation
        temp_path = get_temp_path(self.config, "bgm_raw.wav")
        torchaudio.save(str(temp_path), audio, 44100)

        # Load with pydub for processing
        bgm = AudioSegment.from_file(str(temp_path))

        # Loop with crossfade if duration > 30s
        if duration > 30:
            target_ms = duration * 1000
            crossfade_ms = 3000  # 3 second crossfade

            while len(bgm) < target_ms:
                bgm = bgm.append(bgm[:30000], crossfade=crossfade_ms)

            bgm = bgm[:target_ms]

        # Apply fade in/out for smooth transitions
        bgm = bgm.fade_in(2000).fade_out(4000)

        # Export
        if output_path is None:
            output_path = get_temp_path(self.config, "bgm_generated.wav")

        bgm.export(str(output_path), format="wav")

        self.logger.info(f"BGM generated: {output_path}")
        return output_path

    def generate_sfx(
        self,
        sfx_prompt: str,
        duration: float = 3.0,
        output_path: Optional[Path] = None,
        scene_id: Optional[int] = None,
    ) -> Path:
        """
        Generate a sound effect from a text description.

        Args:
            sfx_prompt: Description of the sound effect
            duration: Duration in seconds (default 3s for SFX)
            output_path: Optional custom output path
            scene_id: Scene ID for unique filename (prevents overwriting)

        Returns:
            Path to generated SFX file
        """
        self._load_model()

        duration = max(1, min(10, duration))  # SFX typically shorter

        # Enhance prompt for SFX quality
        enhanced_prompt = (
            f"{sfx_prompt}, "
            "professional sound effect, "
            "clean recording, "
            "high quality foley"
        )

        self.logger.info(f"Generating SFX ({duration}s): '{sfx_prompt[:40]}...'")

        audio = self._model.generate(enhanced_prompt, steps=50, duration=duration)

        if output_path is None:
            # Use scene_id for unique filename to prevent overwriting
            filename = f"sfx_scene_{scene_id}.wav" if scene_id is not None else f"sfx_{id(sfx_prompt)}.wav"
            output_path = get_temp_path(self.config, filename)

        torchaudio.save(str(output_path), audio, 44100)

        self.logger.info(f"SFX generated: {output_path}")
        return output_path


class AudioEngine:
    """
    Comprehensive audio processing engine for Chronos.

    Handles:
    - Background music via TangoFlux AI generation
    - Dynamic SFX via TangoFlux (no more static files)
    - Voice synthesis via ElevenLabs
    - Professional audio mastering (LUFS normalization, ducking)
    - Smooth transitions and studio-grade mixing
    """

    def __init__(self, config: Config):
        """
        Initialize the Audio Engine.

        Args:
            config: Application configuration
        """
        self.config = config
        self.logger = get_logger()
        self.elevenlabs_client = ElevenLabs(api_key=config.api.elevenlabs_api_key)

        # TangoFlux engine (lazy loaded)
        self._tangoflux = None

    def _get_tangoflux(self) -> TangoFluxEngine:
        """Get or create TangoFlux engine."""
        if self._tangoflux is None:
            self._tangoflux = TangoFluxEngine(self.config)
        return self._tangoflux

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def generate_bgm(self, prompt: str, duration: int) -> Path:
        """
        Generate background music using TangoFlux.

        Args:
            prompt: Music description/mood
            duration: Target duration in seconds

        Returns:
            Path to generated audio file
        """
        self.logger.info(f"Generating BGM ({duration}s): '{prompt[:50]}...'")

        tangoflux = self._get_tangoflux()
        return tangoflux.generate_bgm(prompt, duration)

    def generate_sfx(self, sfx_prompt: str, duration: float = 3.0, scene_id: Optional[int] = None) -> Path:
        """
        Generate a dynamic sound effect using TangoFlux.

        Args:
            sfx_prompt: Description of the sound effect
            duration: Duration in seconds
            scene_id: Scene ID for unique filename

        Returns:
            Path to generated SFX file
        """
        tangoflux = self._get_tangoflux()
        return tangoflux.generate_sfx(sfx_prompt, duration, scene_id=scene_id)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def generate_voiceover(self, text: str, scene_id: int) -> Path:
        """
        Generate voiceover using ElevenLabs.

        Args:
            text: The text to synthesize
            scene_id: Scene identifier for filename

        Returns:
            Path to generated MP3 file
        """
        self.logger.info(f"Generating voiceover for scene {scene_id}")

        try:
            # Generate audio using ElevenLabs
            audio_generator = self.elevenlabs_client.text_to_speech.convert(
                voice_id=self.config.api.elevenlabs_voice_id,
                model_id=self.config.api.elevenlabs_model_id,
                text=text,
                voice_settings={
                    "stability": self.config.api.elevenlabs_stability,
                    "similarity_boost": self.config.api.elevenlabs_similarity_boost,
                }
            )

            # Collect audio bytes from generator
            audio_bytes = b"".join(audio_generator)

            # Save to temp file
            output_path = get_temp_path(self.config, f"voice_scene_{scene_id}.mp3")

            with open(output_path, 'wb') as f:
                f.write(audio_bytes)

            self.logger.info(f"Voiceover generated: {output_path}")
            return output_path

        except Exception as e:
            self.logger.error(f"Voiceover generation failed: {e}")
            raise

    def generate_all_voiceovers(self, scenes: list) -> list[Path]:
        """
        Generate voiceovers for all scenes.

        Args:
            scenes: List of Scene objects

        Returns:
            List of paths to generated voiceover files
        """
        voiceover_paths = []

        for scene in scenes:
            path = self.generate_voiceover(scene.voiceover, scene.id)
            voiceover_paths.append(path)

        return voiceover_paths

    def generate_scene_sfx(self, scenes: list, scene_durations: list[float]) -> list[tuple[Path, int]]:
        """
        Generate dynamic SFX for each scene using TangoFlux.

        Args:
            scenes: List of Scene objects
            scene_durations: List of scene durations

        Returns:
            List of (sfx_path, position_ms) tuples
        """
        sfx_segments = []
        current_position_ms = 0

        for scene, duration in zip(scenes, scene_durations):
            if scene.sfx:
                # Convert SFX category to a descriptive prompt
                sfx_prompts = {
                    "gunshot": "loud gunshot, rifle fire, echoing shot",
                    "whoosh": "fast swoosh sound effect, air rushing, transition whoosh",
                    "ambience": "atmospheric ambient sound, environmental audio",
                    "rain": "heavy rain falling, raindrops on surface, storm ambience",
                    "wind": "howling wind, gusty breeze, wind through trees",
                    "crowd_panic": "panicked crowd, screaming people, chaos sounds",
                    "city_rumble": "city ambience, urban sounds, traffic distant",
                    "impact": "heavy impact, boom sound, crash",
                    "paper": "paper rustling, document shuffling, pages turning",
                    "explosion": "distant explosion, blast sound, rumble",
                    "footsteps": "footsteps walking, boots on ground",
                    "thunder": "thunder rumble, thunderstorm, distant thunder",
                    "fire": "fire crackling, flames burning, bonfire",
                    "water": "water flowing, river stream, water sounds",
                    "door": "door creaking, heavy door opening, wooden door",
                    "clock": "clock ticking, grandfather clock, time passing",
                    "heartbeat": "heartbeat sound, tense heartbeat, pulse",
                }

                sfx_prompt = sfx_prompts.get(scene.sfx, scene.sfx)

                try:
                    # Pass scene.id to ensure unique output file per scene
                    sfx_path = self.generate_sfx(sfx_prompt, duration=3.0, scene_id=scene.id)
                    # Place SFX at start of scene with small offset
                    sfx_position = current_position_ms + 200  # 200ms into scene
                    sfx_segments.append((sfx_path, sfx_position))
                    self.logger.info(f"Generated unique SFX for scene {scene.id}: {scene.sfx} -> {sfx_path}")
                except Exception as e:
                    self.logger.warning(f"Failed to generate SFX for scene {scene.id}: {e}")

            current_position_ms += int(duration * 1000)

        return sfx_segments

    def normalize_lufs(self, audio_path: Path, target_lufs: Optional[int] = None) -> Path:
        """
        Normalize audio to target LUFS using ffmpeg.

        Args:
            audio_path: Path to input audio file
            target_lufs: Target LUFS level (default from config)

        Returns:
            Path to normalized audio file
        """
        if target_lufs is None:
            target_lufs = self.config.audio.target_lufs

        output_path = audio_path.with_stem(f"{audio_path.stem}_normalized")

        self.logger.info(f"Normalizing to {target_lufs} LUFS: {audio_path.name}")

        try:
            # Use ffmpeg loudnorm filter for EBU R128 normalization
            cmd = [
                "ffmpeg",
                "-y",
                "-i", str(audio_path),
                "-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
                "-ar", str(self.config.audio.sample_rate),
                str(output_path),
            ]

            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
            )

            self.logger.info(f"Normalization complete: {output_path}")
            return output_path

        except subprocess.CalledProcessError as e:
            self.logger.error(f"LUFS normalization failed: {e.stderr.decode()}")
            # Return original if normalization fails
            return audio_path

    def apply_ducking(
        self,
        bgm: AudioSegment,
        voice_segments: list[tuple[int, int]],
        duck_db: float = -10.0,
    ) -> AudioSegment:
        """
        Apply ducking to BGM during voice segments.

        Args:
            bgm: Background music AudioSegment
            voice_segments: List of (start_ms, end_ms) tuples for voice
            duck_db: Amount to reduce BGM during voice (negative dB)

        Returns:
            BGM with ducking applied
        """
        self.logger.info("Applying BGM ducking for voice segments")

        # Create a copy of the BGM
        ducked_bgm = AudioSegment.silent(duration=len(bgm))

        current_pos = 0

        for start_ms, end_ms in sorted(voice_segments):
            # Add un-ducked section before voice
            if current_pos < start_ms:
                ducked_bgm = ducked_bgm.overlay(
                    bgm[current_pos:start_ms],
                    position=current_pos,
                )

            # Add ducked section during voice
            ducked_section = bgm[start_ms:end_ms] + duck_db
            ducked_bgm = ducked_bgm.overlay(
                ducked_section,
                position=start_ms,
            )

            current_pos = end_ms

        # Add remaining un-ducked section
        if current_pos < len(bgm):
            ducked_bgm = ducked_bgm.overlay(
                bgm[current_pos:],
                position=current_pos,
            )

        return ducked_bgm

    def _loop_bgm_with_crossfade(self, bgm: AudioSegment, target_duration: int) -> AudioSegment:
        """
        Loop BGM to target duration with smooth crossfades between loops.

        Args:
            bgm: Original BGM AudioSegment
            target_duration: Target duration in milliseconds

        Returns:
            Looped BGM with crossfades
        """
        if len(bgm) >= target_duration:
            return bgm[:target_duration]

        crossfade_duration = 3000  # 3 second crossfade between loops
        result = bgm

        while len(result) < target_duration:
            # Append with crossfade for seamless loop
            result = result.append(bgm, crossfade=min(crossfade_duration, len(bgm) // 2))

        # Trim to exact duration and add fade out
        result = result[:target_duration].fade_out(2000)

        return result

    def mix_audio(
        self,
        voice_path: Path,
        bgm_path: Path,
        sfx_segments: Optional[list[tuple[Path, int]]] = None,
        apply_ending_fade: bool = True,
        total_video_duration: Optional[float] = None,
    ) -> Path:
        """
        Mix voice, BGM, and SFX into final audio track with studio-grade quality.

        Uses professional mixing practices:
        - Voice at 0 dB (primary focus)
        - BGM at -18 to -20 dB (bed level, doesn't compete with voice)
        - SFX at -8 to -10 dB (punchy but not overpowering)
        - Smooth ending fade for professional finish
        - BGM continues after voice ends for smooth outro

        Args:
            voice_path: Path to concatenated voice audio
            bgm_path: Path to background music
            sfx_segments: List of (sfx_path, position_ms) tuples
            apply_ending_fade: Whether to apply fade out at the end
            total_video_duration: Total video duration (if longer than voice, BGM extends)

        Returns:
            Path to mixed audio file
        """
        self.logger.info("Mixing final audio track (studio-grade)")

        # Load audio files
        voice = AudioSegment.from_file(str(voice_path))
        bgm = AudioSegment.from_file(str(bgm_path))

        # Determine total audio duration
        # If video is longer than voice (due to 2s buffer), use video duration
        voice_duration_ms = len(voice)
        if total_video_duration:
            total_duration_ms = int(total_video_duration * 1000)
            self.logger.info(
                f"Voice: {voice_duration_ms/1000:.1f}s, Video: {total_duration_ms/1000:.1f}s"
            )
        else:
            total_duration_ms = voice_duration_ms

        # Loop BGM with crossfade to match total duration
        if len(bgm) < total_duration_ms:
            self.logger.info(f"Extending BGM from {len(bgm)/1000:.1f}s to {total_duration_ms/1000:.1f}s")
            bgm = self._loop_bgm_with_crossfade(bgm, total_duration_ms)
        else:
            bgm = bgm[:total_duration_ms]

        # Professional mixing levels (in dB)
        voice_db = 0   # Reference level
        bgm_db = -18   # Cinematic standard for background music
        sfx_db = -8    # Punchy but not overwhelming

        # Apply volume adjustments to BGM
        bgm = bgm + bgm_db

        # Add fade in to BGM
        bgm = bgm.fade_in(1500)

        # Pad voice with silence to match total duration (BGM continues after voice ends)
        if len(voice) < total_duration_ms:
            silence_needed = total_duration_ms - len(voice)
            voice = voice + AudioSegment.silent(duration=silence_needed)
            self.logger.info(f"Added {silence_needed/1000:.1f}s silence after voice (BGM continues)")

        # Create base mix (voice over BGM)
        mixed = bgm.overlay(voice)

        # Add SFX if provided
        if sfx_segments:
            for sfx_path, position_ms in sfx_segments:
                try:
                    sfx = AudioSegment.from_file(str(sfx_path))
                    sfx = sfx + sfx_db

                    # Add subtle fade in/out to SFX for smoothness
                    sfx = sfx.fade_in(100).fade_out(300)

                    mixed = mixed.overlay(sfx, position=position_ms)
                    self.logger.info(f"Added SFX at {position_ms}ms")
                except Exception as e:
                    self.logger.warning(f"Failed to add SFX: {e}")

        # Apply smooth ending fade for professional finish
        # Fade happens in the last 2 seconds (the buffer after voice ends)
        if apply_ending_fade:
            fade_duration = 2000  # 2 seconds
            mixed = mixed.fade_out(fade_duration)
            self.logger.info("Applied 2s ending fade (BGM fades out after voice ends)")

        # Export final mix
        output_path = get_temp_path(self.config, "final_audio.wav")
        mixed.export(
            str(output_path),
            format="wav",
            parameters=["-ar", str(self.config.audio.sample_rate)],
        )

        self.logger.info(f"Audio mixed: {output_path} ({len(mixed)/1000:.1f}s)")
        return output_path

    def concatenate_voiceovers(
        self,
        voiceover_paths: list[Path],
        scene_durations: list[float],
    ) -> tuple[Path, list[tuple[int, int]]]:
        """
        Concatenate voiceovers with proper timing.

        Voiceovers are placed back-to-back without gaps for tight pacing.

        Args:
            voiceover_paths: List of voiceover file paths
            scene_durations: List of scene durations in seconds

        Returns:
            Tuple of (concatenated audio path, voice segment timings in ms)
        """
        self.logger.info("Concatenating voiceovers")

        combined = AudioSegment.silent(duration=0)
        voice_segments = []
        current_position = 0

        for i, (vo_path, duration) in enumerate(zip(voiceover_paths, scene_durations)):
            # Load voiceover
            vo = AudioSegment.from_file(str(vo_path))

            # Calculate scene duration in ms
            scene_duration_ms = int(duration * 1000)

            # Create scene segment
            if len(vo) < scene_duration_ms:
                # Voiceover is shorter than scene - add padding at end
                padding_needed = scene_duration_ms - len(vo)
                scene_segment = vo + AudioSegment.silent(duration=padding_needed)

                voice_start = current_position
                voice_end = current_position + len(vo)
            else:
                # Voiceover fills or exceeds scene duration
                scene_segment = vo
                voice_start = current_position
                voice_end = current_position + len(vo)

            voice_segments.append((voice_start, voice_end))
            combined += scene_segment
            current_position += len(scene_segment)

        # Export concatenated audio
        output_path = get_temp_path(self.config, "voice_concatenated.wav")
        combined.export(
            str(output_path),
            format="wav",
            parameters=["-ar", str(self.config.audio.sample_rate)],
        )

        self.logger.info(f"Voiceovers concatenated: {output_path}")
        return output_path, voice_segments

    def get_audio_duration(self, audio_path: Path) -> float:
        """
        Get the duration of an audio file in seconds.

        Args:
            audio_path: Path to audio file

        Returns:
            Duration in seconds
        """
        audio = AudioSegment.from_file(str(audio_path))
        return len(audio) / 1000.0
