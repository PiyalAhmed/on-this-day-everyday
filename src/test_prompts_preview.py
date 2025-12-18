#!/usr/bin/env python3
"""
Test Script for Prompt Preview
==============================
Generates a script and displays ALL prompts that will be sent to APIs
WITHOUT actually calling any paid APIs (OpenAI DALL-E, ElevenLabs, etc.)

Use this to verify:
1. Visual prompts are relevant to each scene
2. Date is mentioned in the hook
3. CTA sounds like a question
4. BGM/SFX prompts make sense

Usage:
    python src/test_prompts_preview.py
"""

import sys
from pathlib import Path

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import load_config, setup_logging, get_logger
from fact_checker import FactChecker
from director import Director


def preview_all_prompts():
    """Generate script and preview all prompts without API calls."""

    # Setup
    setup_logging()
    logger = get_logger()

    print("\n" + "=" * 80)
    print("CHRONOS - PROMPT PREVIEW (No API calls)")
    print("=" * 80)

    # Step 1: Get verified event
    print("\n[STEP 1] Fetching verified event from Wikipedia...")
    print("-" * 80)

    fc = FactChecker()
    event = fc.get_verified_event_for_today()

    if not event:
        print("\n❌ FAILED: No suitable event found")
        return False

    print(f"\n✓ SELECTED EVENT:")
    print(f"  Title: {event.title}")
    print(f"  Date: {event.date}")
    print(f"  Year: {event.year}")
    print(f"  Event: {event.event_text}")

    # Step 2: Generate Script
    print("\n" + "-" * 80)
    print("[STEP 2] Generating Script with GPT-4o...")
    print("-" * 80)

    try:
        config = load_config()
        director = Director(config)

        # Generate script
        script = director.generate_script()

        print(f"\n✓ SCRIPT GENERATED:")
        print(f"  Title: {script.title}")
        print(f"  Duration: {script.total_duration}s")
        print(f"  Scenes: {len(script.scenes)}")

        # Step 3: Preview all visual prompts
        print("\n" + "=" * 80)
        print("VISUAL PROMPTS (DALL-E 3)")
        print("=" * 80)
        print("\nThese prompts will be sent to DALL-E 3 for image generation.")
        print("Review them to ensure they match the scene content.\n")

        for scene in script.scenes:
            print(f"\n{'─' * 80}")
            print(f"SCENE {scene.id} ({scene.duration}s)")
            print(f"{'─' * 80}")
            print(f"\n  VOICEOVER:")
            print(f"  \"{scene.voiceover}\"")
            print(f"\n  VISUAL PROMPT:")
            print(f"  \"{scene.visual_prompt}\"")
            print(f"\n  SFX: {scene.sfx or 'None'}")

            # Check if visual matches voiceover
            voiceover_lower = scene.voiceover.lower()
            visual_lower = scene.visual_prompt.lower()

            warnings = []
            # Check for generic prompts
            generic_terms = ['person at desk', 'scientist', 'lab', 'computer screen', 'watching']
            for term in generic_terms:
                if term in visual_lower and term not in voiceover_lower:
                    warnings.append(f"⚠️  Generic term '{term}' in visual but not in voiceover")

            # Check if key elements from voiceover are in visual
            if 'meteor' in voiceover_lower and 'meteor' not in visual_lower and 'fireball' not in visual_lower:
                warnings.append("⚠️  'meteor' in voiceover but not depicted in visual")
            if 'explosion' in voiceover_lower and 'explosion' not in visual_lower and 'explod' not in visual_lower:
                warnings.append("⚠️  'explosion' in voiceover but not depicted in visual")
            if 'ocean' in voiceover_lower and 'ocean' not in visual_lower and 'sea' not in visual_lower:
                warnings.append("⚠️  'ocean/sea' in voiceover but not depicted in visual")

            if warnings:
                print(f"\n  WARNINGS:")
                for w in warnings:
                    print(f"    {w}")

        # Step 4: Check hook for date
        print("\n" + "=" * 80)
        print("HOOK CHECK (First Scene)")
        print("=" * 80)

        first_voiceover = script.scenes[0].voiceover if script.scenes else ""
        print(f"\n  Hook: \"{first_voiceover}\"")

        # Check for date
        date_indicators = ['december', 'january', 'february', 'march', 'april', 'may',
                          'june', 'july', 'august', 'september', 'october', 'november',
                          'on this day', '18th', '18,']
        has_date = any(d in first_voiceover.lower() for d in date_indicators)

        if has_date:
            print(f"\n  ✓ Date is mentioned in hook")
        else:
            print(f"\n  ⚠️  WARNING: No date found in hook!")
            print(f"      The hook should start with 'On [Month] [Day]...' or 'On this day in [Year]...'")

        # Step 5: Check CTA
        print("\n" + "=" * 80)
        print("CTA CHECK (Last Scene)")
        print("=" * 80)

        last_voiceover = script.scenes[-1].voiceover if script.scenes else ""
        print(f"\n  CTA: \"{last_voiceover}\"")

        # Check if it sounds like a question
        question_indicators = ['?', 'what do you', 'did you', 'do you think', 'have you',
                              'can you', 'would you', 'tell me']
        is_question = any(q in last_voiceover.lower() for q in question_indicators)

        if is_question and '?' in last_voiceover:
            print(f"\n  ✓ CTA ends with question mark - good!")
        elif is_question:
            print(f"\n  ⚠️  CTA has question words but no '?' - might sound like statement")
        else:
            print(f"\n  ⚠️  WARNING: CTA doesn't sound like a question!")
            print(f"      Should be something like 'What do YOU think?' or 'Did you know this?'")

        # Step 6: BGM Prompt
        print("\n" + "=" * 80)
        print("BGM PROMPT (TangoFlux)")
        print("=" * 80)

        bgm_prompt = director.enhance_bgm_prompt(script.bgm_mood)
        print(f"\n  Original mood: \"{script.bgm_mood}\"")
        print(f"\n  Enhanced prompt: \"{bgm_prompt}\"")

        # Step 7: SFX Prompts
        print("\n" + "=" * 80)
        print("SFX PROMPTS (TangoFlux)")
        print("=" * 80)

        for scene in script.scenes:
            if scene.sfx:
                sfx_prompt = director.get_sfx_prompt_for_scene(scene)
                print(f"\n  Scene {scene.id} - {scene.sfx}:")
                print(f"    \"{sfx_prompt}\"")

        # Step 8: YouTube Metadata
        print("\n" + "=" * 80)
        print("YOUTUBE METADATA")
        print("=" * 80)

        if script.youtube_metadata:
            print(f"\n  Title: {script.youtube_metadata.title}")
            print(f"\n  Description:\n  {script.youtube_metadata.description}")
            print(f"\n  Tags: {', '.join(script.youtube_metadata.tags)}")
            print(f"\n  Hashtags: {' '.join(script.youtube_metadata.hashtags)}")

        # Summary
        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)
        print(f"\n  ✓ Script generated: {script.title}")
        print(f"  ✓ {len(script.scenes)} scenes, {script.total_duration}s total")
        print(f"  ✓ Source: {script.source_url}")

        issues = []
        if not has_date:
            issues.append("Hook missing date")
        if not is_question:
            issues.append("CTA doesn't sound like question")

        if issues:
            print(f"\n  ⚠️  ISSUES TO FIX: {', '.join(issues)}")
            print(f"      Consider regenerating the script.")
        else:
            print(f"\n  ✓ All checks passed!")

        print("\n" + "=" * 80)
        print("If prompts look good, run: python src/main.py")
        print("=" * 80 + "\n")

        return True

    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = preview_all_prompts()
    sys.exit(0 if success else 1)
