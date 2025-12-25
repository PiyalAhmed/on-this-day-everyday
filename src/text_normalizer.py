#!/usr/bin/env python3
"""
Text Normalizer for TTS
=======================
Normalizes script text to be pronunciation-friendly for ElevenLabs TTS.

Converts:
- Numbers with units: "217 km/h" → "217 kilometers per hour"
- Times: "10:00 p.m." → "10 p.m.", "10:15 p.m." → "ten fifteen p.m."
- Dates: "Dec. 21" → "December 21"
- Abbreviations: "Dr." → "Doctor", "Mr." → "Mister"
- Symbols: "$100" → "100 dollars", "50%" → "50 percent"
- And more...

Usage:
    from text_normalizer import normalize_for_tts

    text = "At 10:00 p.m., winds reached 217 km/h."
    normalized = normalize_for_tts(text)
    # Result: "At 10 p.m., winds reached 217 kilometers per hour."
"""

import re
from typing import Dict, Tuple


# Number to word mapping for times
NUMBERS_TO_WORDS = {
    0: "zero", 1: "one", 2: "two", 3: "three", 4: "four",
    5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
    10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen",
    14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen",
    18: "eighteen", 19: "nineteen", 20: "twenty", 30: "thirty",
    40: "forty", 50: "fifty"
}


def number_to_words(n: int) -> str:
    """Convert a number (0-59) to words for time pronunciation."""
    if n in NUMBERS_TO_WORDS:
        return NUMBERS_TO_WORDS[n]
    elif n < 100:
        tens = (n // 10) * 10
        ones = n % 10
        return f"{NUMBERS_TO_WORDS[tens]} {NUMBERS_TO_WORDS[ones]}"
    return str(n)


def normalize_time(text: str) -> str:
    """
    Normalize time formats for TTS.

    Examples:
        "10:00 p.m." → "10 p.m."
        "10:15 p.m." → "ten fifteen p.m."
        "3:45 a.m." → "three forty five a.m."
    """
    # Pattern: HH:MM a.m./p.m. or HH:MM AM/PM
    pattern = r'\b(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)\b'

    def replace_time(match):
        hour = int(match.group(1))
        minute = int(match.group(2))
        period = match.group(3).lower().replace('.', '.')  # Normalize to a.m./p.m.

        # Ensure period has dots
        if 'am' in period and '.' not in period:
            period = 'a.m.'
        elif 'pm' in period and '.' not in period:
            period = 'p.m.'

        # If minutes are :00, just use hour
        if minute == 0:
            return f"{hour} {period}"
        else:
            # Convert to words for better pronunciation
            hour_word = number_to_words(hour)
            minute_word = number_to_words(minute)
            return f"{hour_word} {minute_word} {period}"

    return re.sub(pattern, replace_time, text, flags=re.IGNORECASE)


def normalize_units(text: str) -> str:
    """
    Normalize measurement units for TTS.

    Examples:
        "217 km/h" → "217 kilometers per hour"
        "50 mph" → "50 miles per hour"
        "100 kg" → "100 kilograms"
        "5 ft" → "5 feet"
    """
    # Speed units
    text = re.sub(r'\b(\d+)\s*km/h\b', r'\1 kilometers per hour', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)\s*kph\b', r'\1 kilometers per hour', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)\s*mph\b', r'\1 miles per hour', text, flags=re.IGNORECASE)

    # Distance units
    text = re.sub(r'\b(\d+)\s*km\b', r'\1 kilometers', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)\s*mi\b', r'\1 miles', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)\s*ft\b', r'\1 feet', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)\s*m\b', r'\1 meters', text, flags=re.IGNORECASE)

    # Weight units
    text = re.sub(r'\b(\d+)\s*kg\b', r'\1 kilograms', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(\d+)\s*lbs?\b', r'\1 pounds', text, flags=re.IGNORECASE)

    # Temperature
    text = re.sub(r'\b(\d+)\s*°C\b', r'\1 degrees Celsius', text)
    text = re.sub(r'\b(\d+)\s*°F\b', r'\1 degrees Fahrenheit', text)

    return text


def normalize_dates(text: str) -> str:
    """
    Normalize date abbreviations for TTS.

    Examples:
        "Dec. 21" → "December 21"
        "Jan. 1st" → "January 1st"
    """
    month_abbrevs = {
        'Jan.': 'January', 'Feb.': 'February', 'Mar.': 'March',
        'Apr.': 'April', 'Jun.': 'June', 'Jul.': 'July',
        'Aug.': 'August', 'Sep.': 'September', 'Sept.': 'September',
        'Oct.': 'October', 'Nov.': 'November', 'Dec.': 'December'
    }

    for abbrev, full in month_abbrevs.items():
        text = text.replace(abbrev, full)

    return text


def normalize_titles(text: str) -> str:
    """
    Normalize title abbreviations for TTS.

    Examples:
        "Dr. Smith" → "Doctor Smith"
        "Mr. Jones" → "Mister Jones"
    """
    titles = {
        'Dr.': 'Doctor',
        'Mr.': 'Mister',
        'Mrs.': 'Missus',
        'Ms.': 'Miss',
        'Prof.': 'Professor',
        'Gen.': 'General',
        'Col.': 'Colonel',
        'Capt.': 'Captain',
        'Lt.': 'Lieutenant',
        'Sgt.': 'Sergeant'
    }

    for abbrev, full in titles.items():
        # Use word boundaries to avoid replacing in middle of sentences
        text = re.sub(rf'\b{re.escape(abbrev)}\s+', f'{full} ', text)

    return text


def normalize_symbols(text: str) -> str:
    """
    Normalize symbols and currency for TTS.

    Examples:
        "$100" → "100 dollars"
        "50%" → "50 percent"
        "#5" → "number 5"
    """
    # Currency
    text = re.sub(r'\$(\d+(?:,\d{3})*(?:\.\d{2})?)', r'\1 dollars', text)
    text = re.sub(r'£(\d+(?:,\d{3})*(?:\.\d{2})?)', r'\1 pounds', text)
    text = re.sub(r'€(\d+(?:,\d{3})*(?:\.\d{2})?)', r'\1 euros', text)

    # Percentage
    text = re.sub(r'\b(\d+(?:\.\d+)?)\s*%', r'\1 percent', text)

    # Number symbol
    text = re.sub(r'#(\d+)', r'number \1', text)

    # Degrees (if not already handled by temperature)
    text = re.sub(r'(\d+)\s*°(?![CF])', r'\1 degrees', text)

    return text


def normalize_ordinals(text: str) -> str:
    """
    Ensure ordinals are spelled out for consistent pronunciation.

    Examples:
        "1st" → "first" (if at start of sentence)
        "21st" → "21st" (keep as is - ElevenLabs handles these well)
    """
    # Only convert ordinals at sentence starts or standalone
    ordinal_map = {
        '1st': 'first', '2nd': 'second', '3rd': 'third', '4th': 'fourth',
        '5th': 'fifth', '6th': 'sixth', '7th': 'seventh', '8th': 'eighth',
        '9th': 'ninth', '10th': 'tenth'
    }

    # Replace at sentence boundaries
    for ordinal, word in ordinal_map.items():
        text = re.sub(rf'\b{ordinal}\b(?=\s+[a-z])', word, text, flags=re.IGNORECASE)

    return text


def normalize_numbers(text: str) -> str:
    """
    Normalize large numbers with commas for better pronunciation.

    Examples:
        "10000" → "10,000"
        "1000000" → "1,000,000"
    """
    # Add commas to large numbers (4+ digits)
    def add_commas(match):
        number = match.group(0)
        # Don't add commas to years or numbers already with commas
        if ',' in number or (len(number) == 4 and number[0] in '12'):
            return number
        return f"{int(number):,}"

    text = re.sub(r'\b\d{4,}\b', add_commas, text)

    return text


def normalize_for_tts(text: str) -> str:
    """
    Master normalization function that applies all normalizations.

    Args:
        text: Raw script text

    Returns:
        TTS-friendly normalized text
    """
    # Apply normalizations in order
    text = normalize_time(text)
    text = normalize_units(text)
    text = normalize_dates(text)
    text = normalize_titles(text)
    text = normalize_symbols(text)
    text = normalize_ordinals(text)
    text = normalize_numbers(text)

    # Clean up multiple spaces
    text = re.sub(r'\s+', ' ', text)

    return text.strip()


def test_normalizer():
    """Test the normalizer with example inputs."""
    test_cases = [
        ("At 10:00 p.m., winds reached 217 km/h.",
         "At 10 p.m., winds reached 217 kilometers per hour."),
        ("Dr. Smith arrived at 3:45 a.m. on Dec. 25.",
         "Doctor Smith arrived at three forty five a.m. on December 25."),
        ("The temperature hit 50°C, or 122°F.",
         "The temperature hit 50 degrees Celsius, or 122 degrees Fahrenheit."),
        ("Cost: $100, speed: 65 mph, distance: 5 mi.",
         "Cost: 100 dollars, speed: 65 miles per hour, distance: 5 miles."),
        ("50% of 10000 people died.",
         "50 percent of 10,000 people died."),
    ]

    print("Testing Text Normalizer:")
    print("=" * 70)

    for original, expected in test_cases:
        result = normalize_for_tts(original)
        status = "✓" if result == expected else "✗"
        print(f"\n{status} Input:    {original}")
        print(f"  Output:   {result}")
        if result != expected:
            print(f"  Expected: {expected}")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    test_normalizer()
