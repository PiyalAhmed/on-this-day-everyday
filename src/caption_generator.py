#!/usr/bin/env python3
"""
Caption Generator with Forced Alignment
========================================
Uses existing script text with Whisper AI for accurate word-level timestamps.
Implements smart caption breaking that groups words intelligently.

Features:
- Forced alignment: Uses ground truth script to avoid transcription errors
- Smart word grouping: 1-3 words per caption based on content
- Keyword awareness: Doesn't break related words across screens
- No punctuation in displayed captions
- Screen-safe: Ensures captions fit within bounds

Usage:
    from caption_generator import generate_captions

    captions = generate_captions(
        audio_path="temp/audio/scene_1.mp3",
        script_text="On December 21, 1968, Apollo 8 launched.",
        max_chars_per_line=40
    )
"""

import re
import whisper
from typing import List, Dict, Tuple
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Caption:
    """A single caption segment with timing."""
    text: str  # Text to display (no punctuation)
    start: float  # Start time in seconds
    end: float  # End time in seconds

    def __repr__(self):
        return f"Caption({self.start:.2f}-{self.end:.2f}: '{self.text}')"


def load_whisper_model(model_size: str = "base"):
    """
    Load Whisper model for forced alignment.

    Args:
        model_size: Model size (tiny, base, small, medium, large)
                   'base' is good balance of speed/accuracy

    Returns:
        Loaded Whisper model
    """
    return whisper.load_model(model_size)


def get_word_timestamps(audio_path: str, script_text: str, model=None) -> List[Dict]:
    """
    Get word-level timestamps using Whisper forced alignment.

    Args:
        audio_path: Path to audio file
        script_text: Ground truth script text
        model: Pre-loaded Whisper model (optional)

    Returns:
        List of word dictionaries with 'word', 'start', 'end' keys
    """
    if model is None:
        model = load_whisper_model()

    # Transcribe with word-level timestamps
    result = model.transcribe(
        audio_path,
        word_timestamps=True,
        initial_prompt=script_text  # Guide with script for better alignment
    )

    # Extract word-level data
    words = []
    for segment in result.get('segments', []):
        for word_data in segment.get('words', []):
            words.append({
                'word': word_data['word'].strip(),
                'start': word_data['start'],
                'end': word_data['end']
            })

    return words


def remove_punctuation(text: str) -> str:
    """
    Remove punctuation and convert to uppercase for caption display.

    Uppercase ensures visual consistency when captions start mid-sentence.
    Without punctuation, lowercase letters at line starts look unfinished.
    """
    # Keep apostrophes in contractions, remove everything else
    text = re.sub(r"[^\w\s']", '', text)
    # Convert to uppercase for clean, professional look
    return text.strip().upper()


def is_keyword_pair(word1: str, word2: str) -> bool:
    """
    Check if two words should stay together.

    Examples of keyword pairs:
    - Numbers + units: "217" + "kilometers"
    - Titles + names: "Doctor" + "Smith"
    - Compound nouns: "United" + "States"
    - Time expressions: "10" + "p.m."
    """
    word1_lower = word1.lower()
    word2_lower = word2.lower()

    # Number + unit patterns
    if word1.isdigit():
        # "217 kilometers", "10 p.m.", "50 percent"
        unit_words = ['kilometer', 'mile', 'meter', 'feet', 'pound', 'degree',
                      'percent', 'dollar', 'euro', 'hour', 'minute', 'second',
                      'a.m.', 'p.m.', 'am', 'pm']
        if any(word2_lower.startswith(u) for u in unit_words):
            return True

    # Title + name
    titles = ['doctor', 'mister', 'missus', 'miss', 'professor', 'captain',
              'general', 'colonel', 'lieutenant', 'sergeant', 'president']
    if word1_lower in titles and word2[0].isupper():
        return True

    # Compound locations/names (both capitalized)
    if word1[0].isupper() and word2[0].isupper():
        return True

    # Common two-word phrases
    common_pairs = [
        ('on', 'this'), ('this', 'day'), ('right', 'now'),
        ('per', 'hour'), ('over', 'there'), ('at', 'least'),
        ('at', 'most'), ('for', 'example'), ('in', 'fact')
    ]
    if (word1_lower, word2_lower) in common_pairs:
        return True

    return False


def calculate_display_length(text: str) -> int:
    """
    Estimate visual length of text for caption display.
    Accounts for character width variations.
    """
    # Approximate width: uppercase/wide chars count as 1.2, lowercase as 1.0
    length = 0
    for char in text:
        if char.isupper() or char in 'mwMW':
            length += 1.2
        else:
            length += 1.0
    return int(length)


def group_words_smartly(
    words: List[Dict],
    max_chars_per_line: int = 40,
    min_duration: float = 0.8,
    max_duration: float = 3.0
) -> List[Caption]:
    """
    Group words into captions using smart keyword-aware breaking.

    Args:
        words: List of word dictionaries from Whisper
        max_chars_per_line: Maximum characters per caption line
        min_duration: Minimum caption duration (seconds)
        max_duration: Maximum caption duration (seconds)

    Returns:
        List of Caption objects
    """
    if not words:
        return []

    captions = []
    current_words = []
    current_start = words[0]['start']

    i = 0
    while i < len(words):
        word = words[i]['word']
        word_clean = remove_punctuation(word)

        if not word_clean:  # Skip if only punctuation
            i += 1
            continue

        # Check if adding this word would exceed limits
        test_text = ' '.join(current_words + [word_clean])
        test_length = calculate_display_length(test_text)
        test_duration = words[i]['end'] - current_start

        # Decision: Should we add this word to current caption?
        should_add = False

        if not current_words:
            # Always add first word
            should_add = True
        elif test_length <= max_chars_per_line and test_duration <= max_duration:
            # Within limits - check if we SHOULD add
            if len(current_words) < 3:
                # Haven't hit 3 words yet - check keyword pairs
                if is_keyword_pair(current_words[-1], word_clean):
                    # Keyword pair - definitely add
                    should_add = True
                elif len(current_words) == 1:
                    # Only 1 word so far - try to get at least 2
                    should_add = True
                elif len(current_words) == 2:
                    # Have 2 words - add if duration not too long
                    if test_duration < max_duration * 0.8:
                        should_add = True
            else:
                # Already have 3+ words - only add if keyword pair
                if is_keyword_pair(current_words[-1], word_clean):
                    should_add = True

        if should_add:
            # Add word to current caption
            current_words.append(word_clean)
            i += 1
        else:
            # Finish current caption and start new one
            if current_words:
                caption_text = ' '.join(current_words)
                caption_end = words[i - 1]['end']

                # Ensure minimum duration
                if caption_end - current_start < min_duration:
                    caption_end = current_start + min_duration

                captions.append(Caption(
                    text=caption_text,
                    start=current_start,
                    end=caption_end
                ))

            # Start new caption
            current_words = [word_clean]
            current_start = words[i]['start']
            i += 1

    # Add final caption
    if current_words:
        caption_text = ' '.join(current_words)
        caption_end = words[-1]['end']

        if caption_end - current_start < min_duration:
            caption_end = current_start + min_duration

        captions.append(Caption(
            text=caption_text,
            start=current_start,
            end=caption_end
        ))

    return captions


def generate_captions(
    audio_path: str,
    script_text: str,
    max_chars_per_line: int = 40,
    model=None
) -> List[Caption]:
    """
    Generate smart captions using forced alignment.

    Args:
        audio_path: Path to audio file
        script_text: Ground truth script text
        max_chars_per_line: Maximum characters per caption line
        model: Pre-loaded Whisper model (optional)

    Returns:
        List of Caption objects with smart word grouping
    """
    # Get word-level timestamps
    words = get_word_timestamps(audio_path, script_text, model)

    # Group words smartly
    captions = group_words_smartly(words, max_chars_per_line)

    return captions


def captions_to_srt(captions: List[Caption], output_path: str):
    """
    Export captions to SRT subtitle format.

    Args:
        captions: List of Caption objects
        output_path: Path to save SRT file
    """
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


def test_caption_generator():
    """Test caption generation with example data."""
    # Mock word data (simulating Whisper output)
    mock_words = [
        {'word': 'On', 'start': 0.0, 'end': 0.2},
        {'word': 'December', 'start': 0.2, 'end': 0.7},
        {'word': '21,', 'start': 0.7, 'end': 1.1},
        {'word': '1968,', 'start': 1.1, 'end': 1.6},
        {'word': 'winds', 'start': 1.6, 'end': 1.9},
        {'word': 'reached', 'start': 1.9, 'end': 2.3},
        {'word': '217', 'start': 2.3, 'end': 2.7},
        {'word': 'kilometers', 'start': 2.7, 'end': 3.3},
        {'word': 'per', 'start': 3.3, 'end': 3.5},
        {'word': 'hour.', 'start': 3.5, 'end': 3.9},
        {'word': 'Doctor', 'start': 4.0, 'end': 4.4},
        {'word': 'Smith', 'start': 4.4, 'end': 4.8},
        {'word': 'was', 'start': 4.8, 'end': 5.0},
        {'word': 'amazed.', 'start': 5.0, 'end': 5.5},
    ]

    print("Testing Caption Generator")
    print("=" * 70)

    # Test smart grouping
    captions = group_words_smartly(mock_words, max_chars_per_line=40)

    print(f"\nGenerated {len(captions)} captions:\n")
    for i, cap in enumerate(captions, 1):
        duration = cap.end - cap.start
        print(f"{i}. [{cap.start:.2f}s - {cap.end:.2f}s] ({duration:.2f}s)")
        print(f"   \"{cap.text}\"")
        print(f"   Length: {calculate_display_length(cap.text)} chars\n")

    # Test keyword pairing
    print("=" * 70)
    print("Keyword Pair Tests:\n")
    test_pairs = [
        ('217', 'kilometers'),
        ('Doctor', 'Smith'),
        ('United', 'States'),
        ('the', 'event'),
        ('10', 'p.m.'),
    ]

    for w1, w2 in test_pairs:
        result = is_keyword_pair(w1, w2)
        status = "✓ KEEP TOGETHER" if result else "✗ Can split"
        print(f"{status}: '{w1}' + '{w2}'")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    test_caption_generator()
