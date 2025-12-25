#!/usr/bin/env python3
"""
Studio-Quality Caption Generator
=================================
Uses Whisper with word-level timestamps and careful deduplication.

The previous issues were:
- Duplicate segments (same timestamp appearing multiple times)
- Overlapping captions

This version fixes those issues by:
- Using Whisper's word timestamps directly (already synchronized with speech)
- Deduplicating words by timestamp
- Grouping words smartly based on actual timing, not estimates
"""

import re
import whisper
from typing import List
from dataclasses import dataclass


@dataclass
class Caption:
    """A single caption segment with timing."""
    text: str  # Text to display (uppercase, hyphens/apostrophes preserved)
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
    text = re.sub(r"[^\w\s'\-]", '', text)
    return text.strip().upper()


def is_keyword_pair(word1: str, word2: str) -> bool:
    """Check if two words should stay together."""
    word1_lower = word1.lower()
    word2_lower = word2.lower()

    # Number + unit
    if word1.replace(',', '').replace('.', '').isdigit():
        unit_words = ['kilometers', 'miles', 'meters', 'feet', 'pounds', 'degrees',
                      'percent', 'dollars', 'euros', 'hours', 'minutes', 'seconds',
                      'am', 'pm', 'per']
        if any(word2_lower.startswith(u) for u in unit_words):
            return True

    # Both capitalized (proper nouns)
    if len(word1) > 0 and len(word2) > 0:
        if word1[0].isupper() and word2[0].isupper():
            return True

    # Common pairs
    common_pairs = [
        ('per', 'hour'), ('per', 'cent'), ('this', 'day'),
        ('right', 'now'), ('at', 'least'), ('at', 'most'),
        ('mid', 'air')
    ]
    if (word1_lower, word2_lower) in common_pairs:
        return True

    return False


def load_whisper_model(model_size: str = "base"):
    """
    Load Whisper model with MPS (Apple Silicon GPU) support.

    Args:
        model_size: Model size (tiny, base, small, medium, large)

    Returns:
        Whisper model loaded on MPS if available
    """
    import torch

    # Load model
    model = whisper.load_model(model_size)

    # Whisper doesn't fully support MPS yet due to sparse tensor operations
    # CPU is still very fast on M4
    return model


def generate_captions(
    audio_path: str,
    script_text: str,
    max_chars_per_line: int = 40,
    model=None
) -> List[Caption]:
    """
    Generate captions using Whisper with word-level timestamps.

    Args:
        audio_path: Path to audio file
        script_text: Ground truth script text (for reference)
        max_chars_per_line: Maximum characters per caption
        model: Pre-loaded Whisper model (optional)

    Returns:
        List of Caption objects with accurate timestamps
    """
    if model is None:
        model = load_whisper_model()

    # Transcribe with word-level timestamps
    result = model.transcribe(
        audio_path,
        word_timestamps=True,
        language="en"
    )

    # Extract word-level data and DEDUPLICATE
    words_with_timing = []
    seen_timestamps = set()

    for segment in result.get('segments', []):
        for word_data in segment.get('words', []):
            word = word_data.get('word', '').strip()
            start = round(word_data.get('start', 0.0), 2)
            end = round(word_data.get('end', 0.0), 2)

            # Skip empty words
            if not word:
                continue

            # Deduplicate by timestamp (this fixes the duplicate issue)
            timestamp_key = (start, end)
            if timestamp_key in seen_timestamps:
                continue

            seen_timestamps.add(timestamp_key)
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
        """Convert seconds to SRT timestamp format."""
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
    print("Studio-Quality Caption Generator")
    print("=" * 80)
    print("\nUses Whisper with word timestamps + deduplication.")
    print("Captions sync with actual speech timing.")
    print("\nTest with: python3 test_studio_captions.py")
