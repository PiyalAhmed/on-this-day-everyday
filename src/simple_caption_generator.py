#!/usr/bin/env python3
"""
Simple Caption Generator
========================
Generates captions by evenly distributing script words across audio duration.
Much more reliable than Whisper's forced alignment which can create duplicate/overlapping segments.

This approach:
- Splits script into words
- Calculates word duration based on total audio length
- Groups 1-3 words per caption
- Keeps keyword pairs together
- All uppercase, no punctuation
"""

import re
import soundfile as sf
from typing import List
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Caption:
    """A single caption segment with timing."""
    text: str  # Text to display (uppercase, no punctuation)
    start: float  # Start time in seconds
    end: float  # End time in seconds

    def __repr__(self):
        return f"Caption({self.start:.2f}-{self.end:.2f}: '{self.text}')"


def remove_punctuation(text: str) -> str:
    """Remove punctuation and convert to uppercase, but keep hyphens and apostrophes."""
    # Keep hyphens and apostrophes - they're part of the words
    # Remove: periods, commas, exclamation, question marks, quotes, etc.
    # Keep: hyphens (-), apostrophes (')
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

    # Title + name (both capitalized)
    titles = ['doctor', 'mister', 'missus', 'miss', 'professor', 'captain',
              'general', 'colonel', 'president', 'saint']
    if word1_lower in titles:
        return True

    # Both capitalized (likely proper nouns)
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
    min_words: int = 1,
    max_words: int = 3
) -> List[Caption]:
    """
    Generate captions by distributing words evenly across audio duration.

    Args:
        audio_path: Path to audio file
        script_text: Script text to caption
        max_chars_per_line: Maximum characters per caption line
        min_words: Minimum words per caption (default: 1)
        max_words: Maximum words per caption (default: 3)

    Returns:
        List of Caption objects
    """
    # Get audio duration
    audio_data, sample_rate = sf.read(audio_path)
    audio_duration = len(audio_data) / sample_rate

    # Remove punctuation and split into words
    clean_text = remove_punctuation(script_text)
    words = clean_text.split()

    if not words:
        return []

    # Calculate average time per word
    time_per_word = audio_duration / len(words)

    # Group words into captions
    captions = []
    current_words = []
    current_start = 0.0
    word_index = 0

    while word_index < len(words):
        current_words.append(words[word_index])
        word_index += 1

        # Check if we should continue grouping
        should_continue = False

        # Don't continue if we've reached max words
        if len(current_words) >= max_words:
            should_continue = False
        # Don't continue if we're at the last word
        elif word_index >= len(words):
            should_continue = False
        # Continue if current text + next word would exceed max chars
        elif word_index < len(words):
            potential_text = ' '.join(current_words + [words[word_index]])
            if len(potential_text) > max_chars_per_line:
                should_continue = False
            # Continue if current and next word are a keyword pair
            elif is_keyword_pair(current_words[-1], words[word_index]):
                should_continue = True
            # Continue if we haven't reached min words yet
            elif len(current_words) < min_words:
                should_continue = True

        # Create caption if we're not continuing
        if not should_continue:
            caption_text = ' '.join(current_words)
            caption_duration = len(current_words) * time_per_word
            caption_end = min(current_start + caption_duration, audio_duration)

            caption = Caption(
                text=caption_text,
                start=current_start,
                end=caption_end
            )
            captions.append(caption)

            # Reset for next caption
            current_start = caption_end
            current_words = []

    return captions


def captions_to_srt(captions: List[Caption], output_path: str):
    """
    Save captions to SRT file.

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


def test_generator():
    """Test the caption generator."""
    print("Simple Caption Generator Test")
    print("=" * 80)

    # Example text
    text = "On December 25, 1986, Iraqi Airways Flight 163 was hijacked mid-air."

    # Simulate word grouping (without actual audio)
    clean_text = remove_punctuation(text)
    words = clean_text.split()

    print(f"\nOriginal: {text}")
    print(f"Clean: {clean_text}")
    print(f"\nWords ({len(words)}): {words}")

    # Simulate grouping
    print("\nGrouping simulation:")
    i = 0
    while i < len(words):
        group = [words[i]]
        i += 1

        while i < len(words) and len(group) < 3:
            if is_keyword_pair(group[-1], words[i]):
                group.append(words[i])
                i += 1
            elif len(' '.join(group + [words[i]])) <= 40:
                group.append(words[i])
                i += 1
            else:
                break

        print(f"  {' '.join(group)}")


if __name__ == "__main__":
    test_generator()
