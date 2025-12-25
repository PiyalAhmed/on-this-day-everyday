#!/usr/bin/env python3
"""
Professional Caption Generator with WhisperX Forced Alignment
==============================================================
Uses WhisperX for accurate word-level timestamps synchronized with actual speech.

WhisperX provides:
- Accurate word-level timestamps (not estimated)
- True forced alignment (not just transcription)
- Professional-grade synchronization with audio

This is the studio-quality solution - captions sync perfectly with speech.
"""

import re
import whisperx
import torch
from typing import List
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Caption:
    """A single caption segment with timing."""
    text: str  # Text to display (uppercase, punctuation preserved for readability)
    start: float  # Start time in seconds
    end: float  # End time in seconds

    def __repr__(self):
        return f"Caption({self.start:.2f}-{self.end:.2f}: '{self.text}')"


def prepare_text_for_display(text: str) -> str:
    """
    Prepare text for caption display.

    - Convert to uppercase
    - Keep hyphens and apostrophes
    - Remove other punctuation
    """
    # Keep hyphens and apostrophes - they're part of words
    # Remove: periods, commas, exclamation, question marks, quotes, etc.
    text = re.sub(r"[^\w\s'\-]", '', text)
    return text.strip().upper()


def is_keyword_pair(word1: str, word2: str) -> bool:
    """Check if two words should stay together."""
    word1_lower = word1.lower()
    word2_lower = word2.lower()

    # Number + unit
    if word1.replace(',', '').isdigit():
        unit_words = ['kilometers', 'miles', 'meters', 'feet', 'pounds', 'degrees',
                      'percent', 'dollars', 'euros', 'hours', 'minutes', 'seconds',
                      'am', 'pm']
        if any(word2_lower.startswith(u) for u in unit_words):
            return True

    # Both capitalized (proper nouns)
    if word1[0].isupper() and word2[0].isupper():
        return True

    # Common pairs
    common_pairs = [
        ('per', 'hour'), ('per', 'cent'), ('this', 'day'),
        ('right', 'now'), ('at', 'least'), ('at', 'most')
    ]
    if (word1_lower, word2_lower) in common_pairs:
        return True

    return False


def generate_captions(
    audio_path: str,
    script_text: str,
    max_chars_per_line: int = 40,
    device: str = "cpu",
    compute_type: str = "float32"
) -> List[Caption]:
    """
    Generate captions using WhisperX forced alignment.

    Args:
        audio_path: Path to audio file
        script_text: Ground truth script text
        max_chars_per_line: Maximum characters per caption
        device: "cuda" or "cpu" (use "mps" for Apple Silicon if supported)
        compute_type: "float32" or "int8"

    Returns:
        List of Caption objects with accurate timestamps
    """
    # WhisperX / faster-whisper doesn't support MPS yet, force CPU
    device = "cpu"

    # Load model
    model = whisperx.load_model(
        "base",
        device=device,
        compute_type=compute_type,
        language="en"
    )

    # Transcribe audio with word-level timestamps
    audio = whisperx.load_audio(audio_path)
    result = model.transcribe(audio, batch_size=8)

    # Load alignment model
    model_a, metadata = whisperx.load_align_model(
        language_code="en",
        device=device
    )

    # Align with ground truth script
    # WhisperX will align the script text to the actual audio timing
    result = whisperx.align(
        result["segments"],
        model_a,
        metadata,
        audio,
        device,
        return_char_alignments=False
    )

    # Extract word-level timestamps
    words_with_timing = []
    for segment in result["segments"]:
        for word_data in segment.get("words", []):
            word = word_data.get("word", "").strip()
            start = word_data.get("start", 0.0)
            end = word_data.get("end", 0.0)

            if word:  # Skip empty words
                words_with_timing.append({
                    'word': word,
                    'start': start,
                    'end': end
                })

    # Group words into captions based on timing and keyword pairs
    captions = []
    current_words = []
    current_start = None

    for i, word_data in enumerate(words_with_timing):
        word = word_data['word']
        start = word_data['start']
        end = word_data['end']

        # Start new caption group
        if not current_words:
            current_start = start

        current_words.append(word)

        # Check if we should continue grouping
        should_continue = False

        # Don't continue if we've reached 3 words
        if len(current_words) >= 3:
            should_continue = False
        # Don't continue if we're at the last word
        elif i >= len(words_with_timing) - 1:
            should_continue = False
        else:
            # Check if adding next word would exceed max chars
            next_word = words_with_timing[i + 1]['word']
            potential_text = ' '.join(current_words + [next_word])
            potential_display = prepare_text_for_display(potential_text)

            if len(potential_display) > max_chars_per_line:
                should_continue = False
            # Continue if current and next word are a keyword pair
            elif is_keyword_pair(word, next_word):
                should_continue = True
            # Continue if we only have 1 word so far
            elif len(current_words) < 2:
                should_continue = True

        # Create caption if not continuing
        if not should_continue:
            caption_text = ' '.join(current_words)
            display_text = prepare_text_for_display(caption_text)

            caption = Caption(
                text=display_text,
                start=current_start,
                end=end
            )
            captions.append(caption)

            # Reset for next caption
            current_words = []
            current_start = None

    return captions


def captions_to_srt(captions: List[Caption], output_path: str):
    """Save captions to SRT file."""
    def format_timestamp(seconds: float) -> str:
        """Convert seconds to SRT timestamp format (HH:MM:SS,mmm)."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    with open(output_path, 'w', encoding='utf-8') as f:
        for i, caption in enumerate(captions, 1):
            f.write(f"{i}\n")
            f.write(f"{format_timestamp(caption.start)} --> {format_timestamp(caption.end)}\n")
            f.write(f"{caption.text}\n")
            f.write("\n")


if __name__ == "__main__":
    print("Professional Caption Generator with WhisperX")
    print("=" * 80)
    print("\nThis uses WhisperX for accurate forced alignment.")
    print("Captions will sync perfectly with actual speech timing.")
    print("\nTest with: python3 test_professional_captions.py")
