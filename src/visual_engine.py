"""
Chronos Visual Engine Module
============================
Handles visual generation and effects:
- DALL-E 3 image generation
- Ken Burns effect animation
- Color grading and post-processing
"""

import asyncio
import io
from pathlib import Path
from typing import Optional, Callable
import base64

import numpy as np
from PIL import Image
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import requests

from utils import Config, get_logger, get_temp_path


class ContentFilterError(Exception):
    """Raised when Gemini image generation rejects a prompt due to content policy."""
    pass


class VisualEngine:
    """
    Visual generation and processing engine for Chronos.

    Handles:
    - Gemini image generation (Nano Banana Pro 3) with automatic prompt sanitization
    - Ken Burns effect (zoom/pan) animation
    - Color grading and visual enhancements
    """

    def __init__(self, config: Config, prompt_refiner: Optional[Callable[[str, str], str]] = None):
        """
        Initialize the Visual Engine.

        Args:
            config: Application configuration
            prompt_refiner: Optional callback to refine rejected prompts (from Director)
        """
        self.config = config
        self.logger = get_logger()
        self.prompt_refiner = prompt_refiner

        # Initialize the appropriate image generation provider
        if config.api.provider == "gemini":
            from google import genai
            self.genai_client = genai.Client(api_key=config.api.gemini_api_key)
            self.image_model = config.api.imagen_model
            self.use_gemini = True
        else:  # openai
            from openai import OpenAI
            self.openai_client = OpenAI(api_key=config.api.openai_api_key)
            self.use_gemini = False

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.RequestException, TimeoutError)),
    )
    def _generate_image_api(self, prompt: str) -> bytes:
        """
        Call image generation API (supports both OpenAI DALL-E and Gemini).

        Args:
            prompt: Image generation prompt

        Returns:
            Image data as bytes

        Raises:
            ContentFilterError: If prompt is rejected by content filter
        """
        try:
            if self.use_gemini:
                # Add explicit aspect ratio instruction for TRUE vertical format
                # Emphasize portrait orientation to prevent landscape-to-portrait rotation
                enhanced_prompt = (
                    f"{prompt}\n\n"
                    f"CRITICAL FRAMING REQUIREMENTS:\n"
                    f"- Generate a TRUE VERTICAL PORTRAIT image (9:16 aspect ratio, 1080x1920 pixels)\n"
                    f"- The scene MUST be composed for VERTICAL MOBILE VIEWING from the start\n"
                    f"- Frame the subject VERTICALLY - with height/depth, NOT width\n"
                    f"- Imagine you're holding a phone vertically - compose for that orientation\n"
                    f"- DO NOT compose a horizontal/landscape scene and rotate it 90 degrees\n"
                    f"- The camera angle should be natural for vertical framing (looking up/down, not side-to-side)\n"
                    f"- Objects should be stacked VERTICALLY in the frame, not spread horizontally\n"
                    f"- This is for YouTube Shorts/TikTok - genuine mobile-first portrait composition"
                )

                # Generate image using Gemini
                response = self.genai_client.models.generate_content(
                    model=self.image_model,
                    contents=enhanced_prompt,
                )

                # Check if response is valid
                if not response or not response.parts:
                    raise ValueError(f"Gemini API returned empty response for prompt: {enhanced_prompt[:100]}")

                # Extract image from response
                for part in response.parts:
                    if part.inline_data is not None:
                        # Get the image bytes directly from inline_data
                        image_data = part.inline_data.data

                        # Convert bytes to PIL Image
                        image = Image.open(io.BytesIO(image_data))

                        # Check if image is actually vertical (height > width)
                        width, height = image.size
                        self.logger.debug(f"Generated image dimensions: {width}x{height}")

                        # If image is horizontal (wider than tall), rotate it or crop it
                        if width > height:
                            self.logger.warning(
                                f"⚠️  Image is horizontal ({width}x{height}). "
                                f"Gemini generated landscape instead of portrait. Rotating..."
                            )
                            image = image.rotate(90, expand=True)

                        # Resize to exact dimensions (1080x1920) while maintaining aspect ratio
                        image = image.resize((1080, 1920), Image.Resampling.LANCZOS)

                        # Convert to bytes
                        img_byte_arr = io.BytesIO()
                        image.save(img_byte_arr, format='PNG')
                        return img_byte_arr.getvalue()

                # If no image found in response
                raise RuntimeError("No image data in Gemini response")

            else:  # OpenAI DALL-E
                response = self.openai_client.images.generate(
                    model=self.config.api.dalle_model,
                    prompt=prompt,
                    size=self.config.api.dalle_size,
                    quality=self.config.api.dalle_quality,
                    n=1,
                )

                # Download image from URL
                image_url = response.data[0].url
                img_response = requests.get(image_url, timeout=60)
                img_response.raise_for_status()

                return img_response.content

        except Exception as e:
            error_str = str(e).lower()
            if "content_policy" in error_str or "safety" in error_str or "rejected" in error_str or "blocked" in error_str:
                raise ContentFilterError(f"Prompt rejected by content filter: {e}") from e
            raise

    def generate_image(self, prompt: str, scene_id: int) -> Path:
        """
        Generate an image for a scene (supports OpenAI DALL-E and Gemini).

        Includes automatic prompt sanitization if rejected by content filter.

        Args:
            prompt: Visual description prompt
            scene_id: Scene identifier for filename

        Returns:
            Path to downloaded image file
        """
        self.logger.info(f"Generating image for scene {scene_id}")

        current_prompt = prompt
        max_refinement_attempts = 2

        for attempt in range(max_refinement_attempts + 1):
            try:
                # Generate image
                image_data = self._generate_image_api(current_prompt)

                # Save image
                output_path = get_temp_path(self.config, f"scene_{scene_id}.png")

                with open(output_path, 'wb') as f:
                    f.write(image_data)

                self.logger.info(f"Image generated: {output_path}")
                return output_path

            except ContentFilterError as e:
                if attempt < max_refinement_attempts and self.prompt_refiner:
                    self.logger.warning(f"Prompt rejected, attempting refinement (attempt {attempt + 1})")
                    current_prompt = self.prompt_refiner(current_prompt, str(e))
                else:
                    self.logger.error(f"Image generation failed after {attempt + 1} attempts")
                    raise

        raise RuntimeError("Image generation failed after all attempts")

    def generate_all_images(self, scenes: list) -> list[Path]:
        """
        Generate images for all scenes.

        Args:
            scenes: List of Scene objects

        Returns:
            List of paths to generated images
        """
        image_paths = []

        for scene in scenes:
            path = self.generate_image(scene.visual_prompt, scene.id)
            image_paths.append(path)

        return image_paths

    def _ease_in_out(self, t: float) -> float:
        """
        Smooth ease-in-out function for natural motion.

        Uses smoothstep for cinematic feel - slow start, smooth middle, slow end.

        Args:
            t: Linear progress (0.0 to 1.0)

        Returns:
            Eased progress (0.0 to 1.0)
        """
        # Smoothstep: 3t^2 - 2t^3
        return t * t * (3.0 - 2.0 * t)

    def apply_ken_burns(
        self,
        image_path: Path,
        duration: float,
        fps: int,
        effect_type: str = "zoom_in",
    ) -> list[np.ndarray]:
        """
        Apply Ken Burns effect to create animated frames from a static image.

        Uses subpixel-accurate transforms and easing for smooth, cinematic motion.

        Args:
            image_path: Path to source image
            duration: Duration of the animation in seconds
            fps: Frames per second
            effect_type: Type of effect ("zoom_in", "zoom_out", "pan_left", "pan_right")

        Returns:
            List of numpy arrays representing frames
        """
        self.logger.info(f"Applying Ken Burns effect: {effect_type} ({duration:.1f}s)")

        # Load image and ensure RGB (no alpha channel)
        img = Image.open(image_path)
        if img.mode == 'RGBA':
            # Convert RGBA to RGB by compositing on black background
            background = Image.new('RGB', img.size, (0, 0, 0))
            background.paste(img, mask=img.split()[3])
            img = background
        elif img.mode != 'RGB':
            img = img.convert('RGB')

        # Keep as PIL Image for smooth transforms
        target_width = self.config.video.width
        target_height = self.config.video.height

        # Calculate number of frames
        num_frames = int(duration * fps)

        frames = []
        zoom_start = self.config.visual.zoom_start
        zoom_end = self.config.visual.zoom_end

        for frame_idx in range(num_frames):
            # Calculate linear progress (0.0 to 1.0)
            linear_progress = frame_idx / max(num_frames - 1, 1)

            # Apply easing for smooth, cinematic motion
            progress = self._ease_in_out(linear_progress)

            if effect_type == "zoom_in":
                # Zoom in: start wider, end tighter (centered)
                zoom = zoom_start + (zoom_end - zoom_start) * progress
                frame = self._crop_and_resize_smooth(
                    img, zoom, 0.5, 0.5, target_width, target_height
                )
            elif effect_type == "zoom_out":
                # Zoom out: start tighter, end wider
                zoom = zoom_end - (zoom_end - zoom_start) * progress
                frame = self._crop_and_resize_smooth(
                    img, zoom, 0.5, 0.5, target_width, target_height
                )
            elif effect_type == "pan_left":
                # Pan from right to left with slight zoom
                center_x = 0.6 - 0.2 * progress  # 0.6 to 0.4
                frame = self._crop_and_resize_smooth(
                    img, 1.08, center_x, 0.5, target_width, target_height
                )
            elif effect_type == "pan_right":
                # Pan from left to right with slight zoom
                center_x = 0.4 + 0.2 * progress  # 0.4 to 0.6
                frame = self._crop_and_resize_smooth(
                    img, 1.08, center_x, 0.5, target_width, target_height
                )
            else:
                # Default to zoom in
                zoom = zoom_start + (zoom_end - zoom_start) * progress
                frame = self._crop_and_resize_smooth(
                    img, zoom, 0.5, 0.5, target_width, target_height
                )

            frames.append(frame)

        return frames

    def _crop_and_resize_smooth(
        self,
        pil_image: Image.Image,
        zoom: float,
        center_x: float,
        center_y: float,
        target_width: int,
        target_height: int,
    ) -> np.ndarray:
        """
        Crop image with zoom factor using floating-point coordinates for smooth animation.

        Uses PIL's transform with BICUBIC interpolation for subpixel accuracy,
        which eliminates the jerky pixel-by-pixel movement.

        Args:
            pil_image: Source PIL Image
            zoom: Zoom factor (1.0 = full image, >1.0 = zoomed in)
            center_x: Horizontal center point (0.0 to 1.0)
            center_y: Vertical center point (0.0 to 1.0)
            target_width: Output width
            target_height: Output height

        Returns:
            Cropped and resized image as numpy array
        """
        orig_width, orig_height = pil_image.size

        # Calculate crop dimensions (floating point for smooth animation)
        crop_width = orig_width / zoom
        crop_height = orig_height / zoom

        # Calculate crop position (floating point)
        crop_x = (orig_width - crop_width) * center_x
        crop_y = (orig_height - crop_height) * center_y

        # Define the crop box with floating point coordinates
        # PIL's crop with transform allows subpixel positioning
        left = crop_x
        top = crop_y
        right = crop_x + crop_width
        bottom = crop_y + crop_height

        # Use transform for subpixel-accurate cropping and resizing
        # This is the key to smooth Ken Burns - avoids integer rounding
        cropped = pil_image.transform(
            (target_width, target_height),
            Image.Transform.EXTENT,
            (left, top, right, bottom),
            Image.Resampling.BICUBIC,
        )

        return np.array(cropped)

    def apply_color_grading(self, frame: np.ndarray) -> np.ndarray:
        """
        Apply color grading to a frame.

        Applies:
        - Brightness adjustment
        - Contrast enhancement

        Args:
            frame: Input frame as numpy array

        Returns:
            Color-graded frame
        """
        # Convert to float for processing
        frame_float = frame.astype(np.float32) / 255.0

        # Apply brightness (darkening)
        brightness = self.config.visual.brightness
        frame_float = frame_float * brightness

        # Apply contrast
        contrast = self.config.visual.contrast / 100.0  # Normalize to 0-1 range
        midpoint = self.config.visual.contrast_midpoint / 255.0

        # Contrast formula: (pixel - midpoint) * contrast + midpoint
        frame_float = (frame_float - midpoint) * (1 + contrast) + midpoint

        # Clip to valid range
        frame_float = np.clip(frame_float, 0, 1)

        # Convert back to uint8
        return (frame_float * 255).astype(np.uint8)

    def process_scene(
        self,
        image_path: Path,
        scene_id: int,
        duration: float,
        fps: int,
    ) -> list[np.ndarray]:
        """
        Process a scene image into animated, graded frames.

        Args:
            image_path: Path to scene image
            scene_id: Scene identifier (used for effect variation)
            duration: Scene duration in seconds
            fps: Frames per second

        Returns:
            List of processed frames ready for video assembly
        """
        # Vary the effect type based on scene ID for visual interest
        effect_types = ["zoom_in", "zoom_out", "pan_left", "pan_right"]
        effect_type = effect_types[scene_id % len(effect_types)]

        # Apply Ken Burns effect
        frames = self.apply_ken_burns(image_path, duration, fps, effect_type)

        # Apply color grading to all frames
        graded_frames = [self.apply_color_grading(frame) for frame in frames]

        self.logger.info(f"Scene {scene_id} processed: {len(graded_frames)} frames")
        return graded_frames

    def load_overlay(self, filename: str) -> Optional[np.ndarray]:
        """
        Load an overlay image.

        Args:
            filename: Overlay filename

        Returns:
            Overlay as numpy array with alpha channel, or None if not found
        """
        overlay_path = self.config.paths.overlays / filename

        if not overlay_path.exists():
            self.logger.warning(f"Overlay not found: {filename}")
            return None

        try:
            img = Image.open(overlay_path)

            # Ensure RGBA format
            if img.mode != 'RGBA':
                img = img.convert('RGBA')

            # Resize to video dimensions
            img = img.resize(
                (self.config.video.width, self.config.video.height),
                Image.Resampling.LANCZOS
            )

            return np.array(img)

        except Exception as e:
            self.logger.error(f"Failed to load overlay {filename}: {e}")
            return None

    def apply_vignette(self, frame: np.ndarray, vignette: np.ndarray) -> np.ndarray:
        """
        Apply vignette overlay to a frame.

        Args:
            frame: Base frame (RGB)
            vignette: Vignette overlay (RGBA)

        Returns:
            Frame with vignette applied
        """
        # Extract alpha channel
        alpha = vignette[:, :, 3:4].astype(np.float32) / 255.0

        # Apply vignette overlay
        vignette_rgb = vignette[:, :, :3].astype(np.float32)
        frame_float = frame.astype(np.float32)

        # Blend: result = frame * (1 - alpha) + vignette * alpha
        result = frame_float * (1 - alpha) + vignette_rgb * alpha

        return result.astype(np.uint8)

    def create_vignette_mask(self) -> np.ndarray:
        """
        Create a programmatic vignette mask if no overlay file exists.

        Returns:
            Vignette mask as RGBA numpy array
        """
        width = self.config.video.width
        height = self.config.video.height

        # Create coordinate grids
        y, x = np.ogrid[:height, :width]

        # Calculate center
        center_x = width / 2
        center_y = height / 2

        # Calculate normalized distance from center
        dist_x = (x - center_x) / (width / 2)
        dist_y = (y - center_y) / (height / 2)

        # Elliptical distance (accounts for aspect ratio)
        distance = np.sqrt(dist_x**2 + dist_y**2)

        # Create vignette falloff (0 at center, 1 at edges)
        vignette_strength = np.clip(distance * 0.8, 0, 1)

        # Create RGBA image (black with varying alpha)
        vignette = np.zeros((height, width, 4), dtype=np.uint8)
        vignette[:, :, 3] = (vignette_strength * 180).astype(np.uint8)  # Alpha channel

        return vignette
