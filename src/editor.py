"""
Chronos Editor Module
=====================
Video compositing, caption generation, and final assembly.
Uses MoviePy for video editing and faster-whisper for transcription.
"""

import os
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (
    VideoClip,
    AudioFileClip,
    VideoFileClip,
    ImageClip,
    CompositeVideoClip,
    concatenate_videoclips,
)
from moviepy.video.fx.all import colorx, lum_contrast, fadeout
from faster_whisper import WhisperModel

from utils import Config, get_logger, get_temp_path, get_font_path, get_overlay_file


class CaptionWord:
    """Represents a single word with timing information."""

    def __init__(self, word: str, start: float, end: float):
        self.word = word
        self.start = start
        self.end = end


class CaptionSegment:
    """Represents a segment of caption text with timing."""

    def __init__(self, words: list[CaptionWord]):
        self.words = words

    @property
    def start(self) -> float:
        return self.words[0].start if self.words else 0

    @property
    def end(self) -> float:
        return self.words[-1].end if self.words else 0

    @property
    def text(self) -> str:
        return " ".join(w.word for w in self.words)


class Editor:
    """
    Video editor and compositor for Chronos.

    Handles:
    - Scene clip assembly
    - Overlay compositing (vignette, film grain)
    - Caption generation with word-level timing
    - Final video rendering
    """

    def __init__(self, config: Config):
        """
        Initialize the Editor.

        Args:
            config: Application configuration
        """
        self.config = config
        self.logger = get_logger()
        self.whisper_model = None

    def _load_whisper(self) -> None:
        """Load Whisper model lazily."""
        if self.whisper_model is not None:
            return

        self.logger.info("Loading faster-whisper model...")

        # Use base model for speed, larger for accuracy
        self.whisper_model = WhisperModel(
            "base",
            device="cpu",  # faster-whisper handles device selection
            compute_type="int8",
        )

        self.logger.info("Whisper model loaded")

    def transcribe_audio(self, audio_path: Path) -> list[CaptionWord]:
        """
        Transcribe audio to get word-level timestamps.

        Args:
            audio_path: Path to audio file

        Returns:
            List of CaptionWord objects with timing
        """
        self._load_whisper()

        self.logger.info(f"Transcribing: {audio_path.name}")

        segments, info = self.whisper_model.transcribe(
            str(audio_path),
            word_timestamps=True,
            language="en",
        )

        words = []
        for segment in segments:
            if segment.words:
                for word_info in segment.words:
                    word = CaptionWord(
                        word=word_info.word.strip(),
                        start=word_info.start,
                        end=word_info.end,
                    )
                    words.append(word)

        self.logger.info(f"Transcribed {len(words)} words")
        return words

    def _group_words_into_segments(
        self,
        words: list[CaptionWord],
        max_words: int = 3,  # Reduced for single line display
    ) -> list[CaptionSegment]:
        """
        Group words into display segments for single-line captions.

        Args:
            words: List of CaptionWord objects
            max_words: Maximum words per segment (default 3 for single line)

        Returns:
            List of CaptionSegment objects
        """
        segments = []
        current_words = []

        for word in words:
            current_words.append(word)

            if len(current_words) >= max_words:
                segments.append(CaptionSegment(current_words))
                current_words = []

        if current_words:
            segments.append(CaptionSegment(current_words))

        return segments

    def _load_font(self) -> ImageFont.FreeTypeFont:
        """Load the configured font or fallback to default."""
        font_path = get_font_path(self.config)

        if font_path and font_path.exists():
            try:
                return ImageFont.truetype(
                    str(font_path),
                    self.config.captions.font_size,
                )
            except Exception as e:
                self.logger.warning(f"Failed to load font: {e}")

        # Fallback to default font
        try:
            return ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc",
                self.config.captions.font_size,
            )
        except Exception:
            return ImageFont.load_default()

    def _hex_to_rgb(self, hex_color: str) -> tuple[int, int, int]:
        """Convert hex color to RGB tuple."""
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    def _wrap_words_to_lines(
        self,
        words: list[CaptionWord],
        font: ImageFont.FreeTypeFont,
        max_width: int,
    ) -> list[list[CaptionWord]]:
        """
        Wrap words into multiple lines that fit within max_width.

        Args:
            words: List of CaptionWord objects
            font: Font to use for measuring
            max_width: Maximum width in pixels

        Returns:
            List of word lists, one per line
        """
        lines = []
        current_line = []
        current_width = 0

        # Create a dummy image for text measurement
        dummy_img = Image.new('RGBA', (1, 1))
        draw = ImageDraw.Draw(dummy_img)

        space_width = draw.textbbox((0, 0), " ", font=font)[2]

        for word in words:
            word_bbox = draw.textbbox((0, 0), word.word, font=font)
            word_width = word_bbox[2] - word_bbox[0]

            # Check if adding this word would exceed max width
            if current_line and current_width + space_width + word_width > max_width:
                # Start a new line
                lines.append(current_line)
                current_line = [word]
                current_width = word_width
            else:
                # Add to current line
                if current_line:
                    current_width += space_width
                current_line.append(word)
                current_width += word_width

        if current_line:
            lines.append(current_line)

        return lines

    def _render_caption_frame(
        self,
        segment: CaptionSegment,
        current_time: float,
        frame_size: tuple[int, int],
    ) -> np.ndarray:
        """
        Render a caption frame with karaoke-style highlighting.

        Args:
            segment: CaptionSegment to render
            current_time: Current video time in seconds
            frame_size: (width, height) of the frame

        Returns:
            RGBA numpy array of the caption overlay
        """
        width, height = frame_size
        font = self._load_font()

        # Create transparent image
        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Colors
        highlight_color = self._hex_to_rgb(self.config.captions.highlight_color)
        text_color = self._hex_to_rgb(self.config.captions.text_color)
        stroke_color = self._hex_to_rgb(self.config.captions.stroke_color)

        # Safe zone margins (YouTube Shorts best practice: 10% padding on sides)
        horizontal_margin = int(width * 0.10)  # 10% margin on each side
        max_text_width = width - (horizontal_margin * 2)

        # For single-line captions, we don't wrap - just use the words directly
        # This ensures captions stay on one line
        lines = [segment.words]  # Single line with all words in segment

        # Calculate line height
        sample_bbox = draw.textbbox((0, 0), "Ay", font=font)
        line_height = sample_bbox[3] - sample_bbox[1]

        # Calculate total text block height (single line)
        total_text_height = line_height

        # Position: CENTER of screen vertically
        # This places captions in the middle where they're most visible
        base_y = (height - total_text_height) // 2

        # Draw each line (single line for clean look)
        for line_idx, line_words in enumerate(lines):
            # Calculate line width for centering
            line_text = " ".join(w.word for w in line_words)
            line_bbox = draw.textbbox((0, 0), line_text, font=font)
            line_width = line_bbox[2] - line_bbox[0]

            # Center the line horizontally
            start_x = (width - line_width) // 2
            y_position = base_y  # Single line, no offset needed

            # Draw each word in the line
            current_x = start_x
            for word in line_words:
                # Determine if this word is currently being spoken
                is_current = word.start <= current_time <= word.end

                # Choose color
                if is_current:
                    color = highlight_color
                else:
                    color = text_color

                # Draw stroke (outline) for better readability
                stroke_width = self.config.captions.stroke_width
                for dx in range(-stroke_width, stroke_width + 1):
                    for dy in range(-stroke_width, stroke_width + 1):
                        if dx != 0 or dy != 0:
                            draw.text(
                                (current_x + dx, y_position + dy),
                                word.word,
                                font=font,
                                fill=stroke_color + (255,),
                            )

                # Draw text
                draw.text(
                    (current_x, y_position),
                    word.word,
                    font=font,
                    fill=color + (255,),
                )

                # Move to next word position
                word_bbox = draw.textbbox((0, 0), word.word + " ", font=font)
                current_x += word_bbox[2] - word_bbox[0]

        return np.array(img)

    def create_caption_clip(
        self,
        words: list[CaptionWord],
        duration: float,
    ) -> VideoClip:
        """
        Create a video clip with animated captions.

        Args:
            words: List of CaptionWord objects
            duration: Total video duration

        Returns:
            VideoClip with caption overlay
        """
        self.logger.info("Creating caption clip")

        segments = self._group_words_into_segments(words)
        frame_size = (self.config.video.width, self.config.video.height)

        def make_frame(t):
            # Find the current segment
            current_segment = None
            for segment in segments:
                if segment.start <= t <= segment.end + 0.3:  # Small buffer after segment
                    current_segment = segment
                    break

            if current_segment is None:
                # Return transparent frame (RGB, black)
                return np.zeros((*frame_size[::-1], 3), dtype=np.uint8)

            # Render caption and extract RGB + alpha
            rgba_frame = self._render_caption_frame(current_segment, t, frame_size)
            return rgba_frame[:, :, :3]  # Return RGB only

        def make_mask(t):
            # Find the current segment
            current_segment = None
            for segment in segments:
                if segment.start <= t <= segment.end + 0.3:
                    current_segment = segment
                    break

            if current_segment is None:
                # Fully transparent mask
                return np.zeros(frame_size[::-1], dtype=np.float64)

            # Render caption and extract alpha channel
            rgba_frame = self._render_caption_frame(current_segment, t, frame_size)
            # Normalize alpha to 0-1 range for mask
            return rgba_frame[:, :, 3].astype(np.float64) / 255.0

        caption_clip = VideoClip(make_frame, duration=duration)
        caption_clip = caption_clip.set_fps(self.config.video.fps)

        # Create and attach mask clip
        mask_clip = VideoClip(make_mask, ismask=True, duration=duration)
        mask_clip = mask_clip.set_fps(self.config.video.fps)
        caption_clip = caption_clip.set_mask(mask_clip)

        return caption_clip

    def create_scene_clip(
        self,
        frames: list[np.ndarray],
        duration: float,
    ) -> VideoClip:
        """
        Create a video clip from processed frames.

        Args:
            frames: List of numpy array frames
            duration: Clip duration in seconds

        Returns:
            VideoClip of the scene
        """
        fps = self.config.video.fps

        def make_frame(t):
            # Calculate frame index
            frame_idx = int(t * fps)
            frame_idx = min(frame_idx, len(frames) - 1)
            return frames[frame_idx]

        clip = VideoClip(make_frame, duration=duration)
        clip = clip.set_fps(fps)

        return clip

    def load_film_grain_clip(self, duration: float) -> Optional[VideoClip]:
        """
        Load and prepare film grain overlay clip.

        Args:
            duration: Required duration

        Returns:
            Looping film grain VideoClip or None
        """
        grain_path = get_overlay_file(self.config, "film_grain.mp4")

        if grain_path is None:
            self.logger.info("Film grain overlay not found, skipping")
            return None

        try:
            grain_clip = VideoFileClip(str(grain_path))

            # Resize to video dimensions
            grain_clip = grain_clip.resize(
                (self.config.video.width, self.config.video.height)
            )

            # Loop to match duration
            if grain_clip.duration < duration:
                loops_needed = int(duration / grain_clip.duration) + 1
                grain_clip = grain_clip.loop(loops_needed)

            grain_clip = grain_clip.subclip(0, duration)

            # Apply opacity
            opacity = self.config.video.film_grain_opacity
            grain_clip = grain_clip.set_opacity(opacity)

            return grain_clip

        except Exception as e:
            self.logger.warning(f"Failed to load film grain: {e}")
            return None

    def load_vignette_clip(self, duration: float) -> Optional[ImageClip]:
        """
        Load vignette overlay as a static clip.

        Args:
            duration: Required duration

        Returns:
            ImageClip with vignette or None
        """
        vignette_path = get_overlay_file(self.config, "vignette.png")

        if vignette_path is None:
            self.logger.info("Vignette overlay not found, creating programmatic one")
            # Create programmatic vignette
            from visual_engine import VisualEngine
            ve = VisualEngine(self.config)
            vignette_array = ve.create_vignette_mask()  # Returns RGBA

            # Separate RGB and Alpha
            rgb_array = vignette_array[:, :, :3]
            alpha_array = vignette_array[:, :, 3].astype(np.float64) / 255.0

            vignette_clip = ImageClip(rgb_array, ismask=False)
            mask_clip = ImageClip(alpha_array, ismask=True)
            vignette_clip = vignette_clip.set_mask(mask_clip)
            vignette_clip = vignette_clip.set_duration(duration)
            vignette_clip = vignette_clip.set_opacity(
                self.config.video.vignette_opacity * 0.5  # Reduce programmatic one
            )
            return vignette_clip

        try:
            vignette_clip = ImageClip(str(vignette_path))
            vignette_clip = vignette_clip.resize(
                (self.config.video.width, self.config.video.height)
            )
            vignette_clip = vignette_clip.set_duration(duration)
            vignette_clip = vignette_clip.set_opacity(
                self.config.video.vignette_opacity
            )

            return vignette_clip

        except Exception as e:
            self.logger.warning(f"Failed to load vignette: {e}")
            return None

    def composite_video(
        self,
        scene_clips: list[VideoClip],
        audio_path: Path,
        caption_words: list[CaptionWord],
    ) -> Path:
        """
        Composite all elements into final video.

        Args:
            scene_clips: List of scene VideoClips
            audio_path: Path to final mixed audio
            caption_words: Word-level caption data

        Returns:
            Path to final video file
        """
        self.logger.info("Compositing final video")

        # Concatenate scene clips
        main_clip = concatenate_videoclips(scene_clips, method="compose")
        duration = main_clip.duration

        self.logger.info(f"Main clip duration: {duration:.2f}s")

        # Build layer stack
        layers = [main_clip]

        # Add vignette overlay
        vignette_clip = self.load_vignette_clip(duration)
        if vignette_clip:
            layers.append(vignette_clip)

        # Add film grain overlay
        grain_clip = self.load_film_grain_clip(duration)
        if grain_clip:
            layers.append(grain_clip)

        # Add captions
        if caption_words:
            caption_clip = self.create_caption_clip(caption_words, duration)
            layers.append(caption_clip)

        # Add audio
        audio_clip = AudioFileClip(str(audio_path))

        # Extend video to match audio duration if audio is longer
        # This ensures we don't cut off voiceovers
        if audio_clip.duration > duration:
            self.logger.info(
                f"Extending video from {duration:.1f}s to {audio_clip.duration:.1f}s to match audio"
            )
            # Extend the last scene to fill the gap
            extension_needed = audio_clip.duration - duration
            last_clip = layers[0]  # Main video clip

            # Create a freeze frame from the last frame
            last_frame = last_clip.get_frame(duration - 0.1)
            freeze_clip = ImageClip(last_frame).set_duration(extension_needed + 0.5)

            # Update main clip with extended version
            extended_main = concatenate_videoclips([last_clip, freeze_clip])
            layers[0] = extended_main
            duration = audio_clip.duration

            # Update other layer durations
            for i in range(1, len(layers)):
                layers[i] = layers[i].set_duration(duration)

        # Composite all layers
        final_video = CompositeVideoClip(layers, size=(self.config.video.width, self.config.video.height))
        final_video = final_video.set_duration(duration)

        # Apply smooth visual fade out at the end for professional finish
        # This creates a cinematic ending that matches the audio fade
        fade_duration = 1.5  # 1.5 second visual fade out
        final_video = final_video.fx(fadeout, fade_duration)
        self.logger.info(f"Applied {fade_duration}s visual fade out for smooth ending")

        final_video = final_video.set_audio(audio_clip)

        # Render to file
        output_path = get_temp_path(self.config, "final_video.mp4")

        self.logger.info(f"Rendering video to {output_path}")

        final_video.write_videofile(
            str(output_path),
            fps=self.config.video.fps,
            codec=self.config.video.codec,
            audio_codec=self.config.video.audio_codec,
            audio_bitrate=self.config.video.audio_bitrate,
            preset="medium",
            threads=4,
            logger=None,  # Suppress moviepy's verbose logging
        )

        # Clean up
        final_video.close()
        audio_clip.close()
        for clip in scene_clips:
            clip.close()

        self.logger.info(f"Video rendered: {output_path}")
        return output_path

    def render_final_video(
        self,
        processed_scenes: list[tuple[list[np.ndarray], float]],
        audio_path: Path,
        voice_audio_path: Path,
        caption_words: list[CaptionWord] = None,
    ) -> Path:
        """
        High-level method to render the final video.

        Args:
            processed_scenes: List of (frames, duration) tuples
            audio_path: Path to mixed audio
            voice_audio_path: Path to voice-only audio for transcription
            caption_words: Optional pre-generated caption words (if None, will transcribe)

        Returns:
            Path to final rendered video
        """
        self.logger.info("Starting final video render")

        # Create scene clips
        scene_clips = []
        for frames, duration in processed_scenes:
            clip = self.create_scene_clip(frames, duration)
            scene_clips.append(clip)

        # Use pre-generated captions if provided, otherwise transcribe
        if caption_words is None:
            self.logger.info("No pre-generated captions provided, transcribing audio...")
            caption_words = self.transcribe_audio(voice_audio_path)
        else:
            self.logger.info(f"Using {len(caption_words)} pre-generated caption words")

        # Composite and render
        output_path = self.composite_video(
            scene_clips,
            audio_path,
            caption_words,
        )

        return output_path
