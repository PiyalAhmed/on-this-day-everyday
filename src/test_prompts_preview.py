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
        print(f"  Estimated Duration: {script.total_duration}s")
        print(f"  Scenes: {len(script.scenes)}")

        # Duration validation preview
        estimated_actual = script.total_duration * 1.15
        print(f"\n  Duration Analysis:")
        print(f"    GPT Estimate: {script.total_duration}s")
        print(f"    Likely Actual Voice: ~{estimated_actual:.0f}s (GPT estimates are 10-20% short)")

        if script.total_duration < 40:
            print(f"    ❌ CRITICAL: This would be REJECTED (< 40s minimum)")
        elif script.total_duration > 58:
            print(f"    ❌ CRITICAL: This would be REJECTED (> 58s, exceeds 60s limit)")
        elif script.total_duration < 45:
            print(f"    ⚠️  WARNING: On the SHORT side (may underperform)")
        elif script.total_duration > 55:
            print(f"    ⚠️  WARNING: On the LONG side (close to limit)")
        else:
            print(f"    ✅ OPTIMAL: Duration in target range (45-55s)")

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

        # Step 5: Check ENDING (should be natural, not CTA)
        print("\n" + "=" * 80)
        print("ENDING CHECK (Last Scene) - Should be NATURAL, not CTA")
        print("=" * 80)

        last_voiceover = script.scenes[-1].voiceover if script.scenes else ""
        print(f"\n  Final Scene: \"{last_voiceover}\"")

        # Check for forced CTA language (should NOT be present)
        cta_indicators = ['what do you', 'did you know', 'do you think', 'let me know',
                         'comment below', 'tell me', 'your thoughts', '?']
        has_cta = any(indicator in last_voiceover.lower() for indicator in cta_indicators)

        if not has_cta:
            print(f"\n  ✅ EXCELLENT: Natural documentary-style ending!")
            print(f"      No forced questions or engagement bait - sounds professional")
        else:
            print(f"\n  ❌ WARNING: Ending contains CTA/question language!")
            print(f"      This sounds forced and unprofessional, like generic AI content")
            print(f"      SHOULD BE: A powerful statement that concludes the story")
            print(f"      Examples: 'The site remains radioactive for 20,000 years.'")
            print(f"                'History remembers this as the day everything changed.'")

        # Check for substantive content throughout
        print("\n" + "=" * 80)
        print("CONTENT QUALITY CHECK")
        print("=" * 80)

        vague_terms = ['something', 'somehow', 'very', 'really', 'quite', 'just',
                      'many people', 'it was incredible', 'people say']
        issues = []

        for scene in script.scenes:
            scene_text = scene.voiceover.lower()
            for term in vague_terms:
                if term in scene_text:
                    issues.append(f"Scene {scene.id}: Contains vague term '{term}'")

        if issues:
            print(f"\n  ⚠️  Found {len(issues)} vague/filler language issues:")
            for issue in issues[:5]:  # Show first 5
                print(f"      • {issue}")
            if len(issues) > 5:
                print(f"      ... and {len(issues) - 5} more")
            print(f"\n      These terms reduce information density. Use specific facts instead.")
        else:
            print(f"\n  ✅ No vague language detected - content appears substantive!")

        # Step 6: BGM Prompt
        print("\n" + "=" * 80)
        print("BGM PROMPT (TangoFlux) - AI GENERATED")
        print("=" * 80)

        print(f"\n  Original mood: \"{script.bgm_mood}\"")
        print(f"\n  AI-Generated BGM prompt:")
        print(f"    \"{script.bgm_prompt}\"")

        # Step 7: SFX Prompts
        print("\n" + "=" * 80)
        print("SFX PROMPTS (TangoFlux) - AI GENERATED")
        print("=" * 80)
        print("\nThese prompts are context-aware and unique to each scene.\n")

        for scene in script.scenes:
            if scene.sfx:
                print(f"\n  Scene {scene.id} - Category: [{scene.sfx}]")
                print(f"    Voiceover: \"{scene.voiceover[:60]}...\"")
                print(f"    AI-Generated SFX Prompt:")
                print(f"      \"{scene.sfx_prompt}\"")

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
