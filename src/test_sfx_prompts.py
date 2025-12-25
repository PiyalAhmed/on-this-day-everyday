#!/usr/bin/env python3
"""
Test Script for SFX Prompts
===========================
Examines all videos in the output folder and displays the AI-generated
SFX and BGM prompts stored in each video's JSON file.

This helps verify:
1. If SFX prompts are unique per scene (they should be - AI-generated)
2. If BGM prompts match the video's historical context
3. Full traceability of audio generation

Usage:
    python src/test_sfx_prompts.py
"""

import sys
import json
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Any, Optional

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.web.config import get_config


def get_script_from_json(json_path: Path) -> Optional[Dict[str, Any]]:
    """Load script data from JSON file."""
    try:
        with open(json_path, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"  ⚠️  Error reading {json_path.name}: {e}")
        return None


def find_all_videos() -> List[tuple]:
    """Find all videos in the output folder."""
    config = get_config()
    output_dir = config.output_dir

    if not output_dir.exists():
        print(f"❌ Output directory not found: {output_dir}")
        return []

    videos = []

    for date_folder in sorted(output_dir.iterdir(), reverse=True):
        if not date_folder.is_dir() or date_folder.name.startswith("."):
            continue

        for json_file in date_folder.glob("*.json"):
            video_file = json_file.with_suffix(".mp4")
            if video_file.exists():
                videos.append((date_folder.name, json_file, video_file))

    return videos


def analyze_sfx_prompts():
    """Analyze AI-generated SFX and BGM prompts for all videos."""

    print("\n" + "=" * 80)
    print("🔊 AI-GENERATED AUDIO PROMPT ANALYZER")
    print("=" * 80)

    print("\n✅ SFX and BGM prompts are now AI-generated based on scene context!")
    print("   Each scene gets a unique, context-aware SFX prompt.")
    print("   BGM prompts are tailored to the historical event's era and mood.")

    # Find all videos
    print("\n" + "-" * 80)
    print("📹 ANALYZING VIDEOS IN OUTPUT FOLDER")
    print("-" * 80)

    videos = find_all_videos()

    if not videos:
        print("\n❌ No videos found in output folder")
        return

    print(f"\nFound {len(videos)} videos")

    # Track SFX usage across all videos
    sfx_by_video = []
    unique_sfx_prompts = set()

    for date_folder, json_path, video_path in videos:
        data = get_script_from_json(json_path)
        if not data:
            continue

        title = data.get("title", json_path.stem)
        bgm_prompt = data.get("bgm_prompt")
        bgm_mood = data.get("bgm_mood")
        scenes = data.get("scenes", [])

        video_info = {
            "date": date_folder,
            "title": title,
            "bgm_mood": bgm_mood,
            "bgm_prompt": bgm_prompt,
            "sfx_list": []
        }

        for scene in scenes:
            sfx = scene.get("sfx")
            sfx_prompt = scene.get("sfx_prompt")
            if sfx:
                video_info["sfx_list"].append({
                    "scene_id": scene.get("id"),
                    "sfx_category": sfx,
                    "sfx_prompt": sfx_prompt,
                    "voiceover": scene.get("voiceover", "")[:60]
                })
                if sfx_prompt:
                    unique_sfx_prompts.add(sfx_prompt)

        sfx_by_video.append(video_info)

    # Display audio prompts per video
    print("\n" + "=" * 80)
    print("📊 AUDIO PROMPTS PER VIDEO")
    print("=" * 80)

    for video in sfx_by_video:
        print(f"\n{'─' * 80}")
        print(f"📅 {video['date']}")
        print(f"🎬 {video['title']}")
        print(f"{'─' * 80}")

        # BGM Prompt
        print(f"\n  🎵 BGM MOOD: {video['bgm_mood'] or 'N/A'}")
        if video['bgm_prompt']:
            print(f"  🎵 AI-GENERATED BGM PROMPT:")
            print(f"     \"{video['bgm_prompt'][:100]}...\"" if len(video['bgm_prompt'] or '') > 100 else f"     \"{video['bgm_prompt']}\"")
        else:
            print(f"  ⚠️  No AI-generated BGM prompt (older video format)")

        # SFX Prompts
        if video["sfx_list"]:
            print(f"\n  🔊 SFX BY SCENE:")
            for sfx_info in video["sfx_list"]:
                print(f"\n    Scene {sfx_info['scene_id']}: [{sfx_info['sfx_category']}]")
                print(f"      Voiceover: \"{sfx_info['voiceover']}...\"")
                if sfx_info['sfx_prompt']:
                    print(f"      AI Prompt: \"{sfx_info['sfx_prompt']}\"")
                else:
                    print(f"      ⚠️  No AI-generated prompt (older format or fallback)")
        else:
            print("\n  ⚠️  No scene data available in JSON")
            print("      This video was generated before scene data was saved to JSON.")

    # Summary statistics
    print("\n" + "=" * 80)
    print("📈 SUMMARY STATISTICS")
    print("=" * 80)

    total_sfx = sum(len(v["sfx_list"]) for v in sfx_by_video)
    videos_with_prompts = sum(1 for v in sfx_by_video if v.get("bgm_prompt"))

    print(f"\n  Total videos analyzed: {len(sfx_by_video)}")
    print(f"  Videos with AI-generated BGM prompts: {videos_with_prompts}")
    print(f"  Total SFX instances: {total_sfx}")
    print(f"  Unique SFX prompts: {len(unique_sfx_prompts)}")

    if unique_sfx_prompts:
        print(f"\n  ✅ SFX prompts are {'UNIQUE' if len(unique_sfx_prompts) == total_sfx else 'VARIED'}")
        if len(unique_sfx_prompts) < total_sfx:
            print(f"     ({total_sfx - len(unique_sfx_prompts)} prompts reused across videos)")
    else:
        print("\n  ⚠️  No AI-generated SFX prompts found")
        print("      Videos may be from before the AI prompt generation feature.")

    # Check temp/script.json if it exists
    print("\n" + "=" * 80)
    print("📝 CURRENT SCRIPT (temp/script.json)")
    print("=" * 80)

    temp_script = Path(__file__).parent.parent / "temp" / "script.json"
    if temp_script.exists():
        try:
            with open(temp_script, "r") as f:
                script_data = json.load(f)

            print(f"\n  Title: {script_data.get('title', 'Unknown')}")
            print(f"  Scenes: {len(script_data.get('scenes', []))}")

            bgm_prompt = script_data.get("bgm_prompt")
            if bgm_prompt:
                print(f"\n  🎵 AI-Generated BGM Prompt:")
                print(f"     \"{bgm_prompt[:100]}...\"" if len(bgm_prompt) > 100 else f"     \"{bgm_prompt}\"")

            scenes = script_data.get("scenes", [])
            if scenes:
                print("\n  🔊 AI-Generated SFX Prompts:")
                for scene in scenes:
                    sfx = scene.get("sfx")
                    sfx_prompt = scene.get("sfx_prompt")
                    if sfx:
                        print(f"\n    Scene {scene.get('id')}: [{sfx}]")
                        if sfx_prompt:
                            print(f"      \"{sfx_prompt}\"")
                        else:
                            print(f"      ⚠️  No AI prompt generated")
                    else:
                        print(f"\n    Scene {scene.get('id')}: No SFX")
            else:
                print("\n  ⚠️  No scenes found in script")

        except Exception as e:
            print(f"\n  ❌ Error reading temp/script.json: {e}")
    else:
        print("\n  ⚠️  temp/script.json not found")
        print("      Run video generation first to create a script")

    print("\n" + "=" * 80)
    print("✅ AI-GENERATED PROMPTS NOW IN USE")
    print("=" * 80)
    print("""
  The system now generates:

  1. CONTEXT-AWARE SFX PROMPTS: Each scene's SFX prompt is generated by AI
     based on the voiceover content and visual prompt. This ensures unique,
     scene-specific sound effects that match the action.

  2. CONTEXT-AWARE BGM PROMPTS: Background music prompts are generated based
     on the entire script's context, including the historical era and mood.

  3. FULL TRACEABILITY: All prompts are saved in the output JSON file for
     each video, enabling analysis and debugging.
""")

    print("=" * 80)


if __name__ == "__main__":
    analyze_sfx_prompts()
