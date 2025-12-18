#!/usr/bin/env python3
"""
Test Script for Event Selection and Script Generation
======================================================
Tests the fact checker's event selection algorithm and generates a script
without producing the full video. Use this to verify event quality before
running the main pipeline.

Usage:
    python src/test_event_selection.py
"""

import sys
from pathlib import Path

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import load_config, setup_logging, get_logger
from fact_checker import FactChecker
from director import Director


def test_event_selection_and_script():
    """Test event selection and script generation."""

    # Setup
    setup_logging()
    logger = get_logger()

    print("\n" + "=" * 70)
    print("CHRONOS - EVENT SELECTION & SCRIPT GENERATION TEST")
    print("=" * 70)

    # Step 1: Test Fact Checker
    print("\n[STEP 1] Testing Wikipedia API and Event Selection Algorithm...")
    print("-" * 70)

    fc = FactChecker()
    event = fc.get_verified_event_for_today()

    if not event:
        print("\n❌ FAILED: No suitable event found")
        return False

    print(f"\n✓ SELECTED EVENT:")
    print(f"  Title: {event.title}")
    print(f"  Year: {event.year}")
    print(f"  Description: {event.description}")
    print(f"  URL: {event.wikipedia_url}")
    print(f"\n  Event Text:")
    print(f"  {event.event_text}")
    print(f"\n  Summary (first 400 chars):")
    print(f"  {event.summary[:400]}...")

    # Step 2: Generate Script
    print("\n" + "-" * 70)
    print("[STEP 2] Generating Viral Script with GPT-4o...")
    print("-" * 70)

    try:
        config = load_config()
        director = Director(config)

        # Generate script (this will use the fact checker internally)
        script = director.generate_script()

        print(f"\n✓ SCRIPT GENERATED:")
        print(f"  Title: {script.title}")
        print(f"  Topic: {script.topic}")
        print(f"  Duration: {script.total_duration}s")
        print(f"  Scenes: {len(script.scenes)}")
        print(f"  Source: {script.source_url}")

        # Print scenes
        print("\n" + "-" * 70)
        print("SCRIPT SCENES:")
        print("-" * 70)
        for scene in script.scenes:
            print(f"\n  Scene {scene.id} ({scene.duration}s):")
            print(f"    Voiceover: {scene.voiceover}")
            print(f"    Visual: {scene.visual_prompt[:100]}...")
            if scene.sfx:
                print(f"    SFX: {scene.sfx}")

        # Print YouTube metadata
        if script.youtube_metadata:
            print("\n" + "-" * 70)
            print("YOUTUBE METADATA:")
            print("-" * 70)
            print(f"\n  Title: {script.youtube_metadata.title}")
            print(f"\n  Description:\n  {script.youtube_metadata.description}")
            print(f"\n  Tags: {', '.join(script.youtube_metadata.tags)}")
            print(f"\n  Hashtags: {' '.join(script.youtube_metadata.hashtags)}")

        # Print TOML format
        print("\n" + "-" * 70)
        print("TOON FORMAT (TOML):")
        print("-" * 70)
        print(script.to_toml())

        print("\n" + "=" * 70)
        print("✓ TEST COMPLETED SUCCESSFULLY")
        print("=" * 70)
        print("\nIf you're happy with this event and script, run:")
        print("  python src/main.py")
        print("\nTo test with a different event, run this script again.")
        print("=" * 70 + "\n")

        return True

    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = test_event_selection_and_script()
    sys.exit(0 if success else 1)
