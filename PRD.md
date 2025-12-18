# Project Requirement Document (PRD)

**Project Name:** Chronos: Automated Studio-Grade History Shorts Generator
**Target Platform:** macOS (Apple Silicon M4)
**Version:** 1.0
**Date:** December 16, 2025

---

## 1. Executive Summary
**Objective:**
Develop a fully automated, local Python application that produces one "Studio Grade" YouTube Short (vertical 9:16) daily. The content niche is "On This Day" (Dark/Dramatic History).

**Core Philosophy:**
"No Compromise Quality." The system must simulate a human editor by utilizing high-end generative AI (DALL-E 3, MusicGen-Large) combined with professional compositing techniques (Ken Burns effects, film overlays, dynamic captioning, and mastered audio).

**Hardware Constraint:**
The application must be optimized for the **Mac Mini M4** using Metal Performance Shaders (MPS) for local inference tasks.

---

## 2. Technical Architecture

### 2.1 Tech Stack
*   **Core Language:** Python 3.10+
*   **Orchestration:** `asyncio` for parallel asset generation.
*   **Scripting/Direction:** OpenAI API (`gpt-4o`).
*   **Visual Generation:** OpenAI API (`dall-e-3`).
*   **Voice Synthesis:** ElevenLabs API (High-Quality Latency Mode).
*   **Music Generation:** `facebook/musicgen-large` (Local inference via `torch` + `mps`).
*   **Video Compositing:** `MoviePy` (v1.0.3 stable recommended).
*   **Audio Mastering:** `ffmpeg` (via `pydub`) for LUFS normalization.
*   **Captions:** `faster-whisper` (Local inference).
*   **Configuration:** `toml` for script parsing, `yaml` for app config.

### 2.2 Directory Structure
The project must strictly adhere to this structure to support the "Librarian" asset logic:

```text
/chronos-bot
│
├── /assets
│   ├── /sfx              # PRE-REQUISITE: High-fidelity WAV files (48kHz)
│   │   ├── /gunshot      # Multiple variations (e.g., bang1.wav, bang2.wav)
│   │   ├── /whoosh       # Transition sounds
│   │   ├── /ambience     # Rain, wind, crowd_panic, city_rumble
│   │   ├── /impact       # Cinematic hits/booms
│   │   └── /paper        # Writing, crumbling sounds
│   │
│   ├── /overlays         # Visual textures
│   │   ├── film_grain.mp4  # 4K/1080p overlay with alpha or black bg
│   │   └── vignette.png    # High-res transparent PNG with dark corners
│   │
│   └── /fonts            # Custom typography (e.g., Montserrat-ExtraBold.ttf)
│
├── /output               # Final rendered MP4s (YYYY-MM-DD.mp4)
├── /temp                 # Staging area for DALL-E images and raw MP3s (cleared post-run)
├── /src
│   ├── main.py           # Entry point and scheduler
│   ├── director.py       # GPT-4o interface & TOON parser
│   ├── audio_engine.py   # MusicGen-Large (MPS) & SFX Layering
│   ├── visual_engine.py  # DALL-E 3 fetcher & Ken Burns math
│   ├── editor.py         # MoviePy assembly & Captioning
│   └── utils.py          # Logging, file management
│
├── config.yaml           # API Keys, Voice IDs, Path configurations
└── requirements.txt
```

---

## 3. Data Schema (TOON Format)

The `Director` module must output scripts in **TOON** format. This schema drives the entire production pipeline.

```toml
title = "The Day The Music Died"
topic = "Buddy Holly Crash"
bgm_mood = "Somber, acoustic guitar, low fidelity, emotional, vinyl crackle"

[[scenes]]
id = 1
duration = 5
voiceover = "February 3rd, 1959. A day etched in tragedy."
# DALL-E Prompt Constraint: Must specify style (Photorealistic/Cinematic)
visual_prompt = "A snowy cornfield in Iowa at night, 1950s style black and white photo, grain, ominous atmosphere, smoking plane wreckage in distance, photorealistic, 8k"
# SFX Tag maps to /assets/sfx/{tag_folder}
sfx = "wind_howling"

[[scenes]]
id = 2
duration = 4
voiceover = "Three legends boarded the plane, but none returned."
visual_prompt = "Close up of a vintage 1950s microphone on a dark stage, spotlight, dust motes, cinematic lighting"
sfx = "impact_boom"
```

---

## 4. Functional Requirements

### 4.1 Module: The Director (LLM)
*   **Input:** System Date.
*   **Process:**
    1.  Query GPT-4o for a historical event on this date that fits the "Dark/Mystery/Stoic" niche.
    2.  Generate a 60-second script structured in TOON.
*   **Constraints:**
    *   No intros ("Welcome back"). Jump straight to the hook.
    *   Visual prompts must force a consistent art style (e.g., "Vintage Kodachrome" or "Cinematic Noir").

### 4.2 Module: Audio Engine (M4 Optimized)
*   **MusicGen-Large Implementation:**
    *   **Device:** Must enforce `torch.device("mps")`.
    *   **Parameters:** `guidance_scale=3.5` (high adherence to prompt), `duration=60`.
    *   **Prompting:** Inject keywords: "High fidelity, wide stereo, cinematic mastering" into the BGM mood.
*   **SFX Librarian:**
    *   Logic: When parsing `sfx="gunshot"`, the system must look in `/assets/sfx/gunshot/` and select a **random** file (e.g., `gunshot_04.wav`).
    *   This prevents auditory fatigue (repetitiveness).
*   **Mastering:**
    *   Apply EBU R128 Normalization (-14 LUFS) to the generated BGM using `pydub`/`ffmpeg` to ensure it doesn't overpower the voice.

### 4.3 Module: Visual Engine (DALL-E + Ken Burns)
*   **Generation:**
    *   Fetch images from DALL-E 3.
    *   Resolution: `1024x1792` (Vertical).
    *   Quality: `hd`.
*   **Animation (Ken Burns):**
    *   Static images are forbidden.
    *   Implement a mathematical crop function in MoviePy that performs a smooth **Linear Zoom (1.0x -> 1.1x)** or **Pan** over the scene's duration.
*   **Studio Look:**
    *   Apply `vfx.colorx(0.9)` (Slight darkening).
    *   Apply `vfx.lum_contrast(0, 30, 128)` (Contrast boost).

### 4.4 Module: The Editor (Compositing)
*   **Layering Stack:**
    1.  **Base:** Animated DALL-E Clips.
    2.  **Overlay 1:** `vignette.png` (Static).
    3.  **Overlay 2:** `film_grain.mp4` (Looping, Blend Mode: Screen/Overlay, Opacity: 0.15).
    4.  **Audio:** Voice (Vol 1.0) + SFX (Vol 0.7) + BGM (Vol 0.15 with auto-ducking during speech).
*   **Captions (Whisper):**
    *   Run `faster-whisper` on the final voice track to get timestamps.
    *   Render "Karaoke Style" captions:
        *   Font: Montserrat ExtraBold.
        *   Current Word: **Yellow** (#FFD700) with Black Stroke.
        *   Surrounding Words: **White** or **Hidden**.
        *   Position: Center (avoiding YouTube UI safe zones).

---

## 5. Development Guidelines for Claude Code

1.  **MPS Verification:** The code must include a check `if torch.backends.mps.is_available()` before initializing MusicGen.
2.  **Error Handling:**
    *   **OOM Protection:** If MusicGen-Large crashes (Out of Memory), the system must fallback to a "Safety Folder" of pre-generated ambient tracks in `/assets/fallback_bgm/`.
    *   **Content Filter:** If DALL-E rejects a prompt (safety violation), the system must catch the error, ask GPT-4o to "sanitize" the prompt, and retry automatically.
3.  **Configurability:** Do not hardcode API keys or file paths. Use `config.yaml`.
4.  **Dependencies:** Ensure `ffmpeg` is installed via Homebrew (`brew install ffmpeg`) and linked correctly for `pydub`.

---

## 6. Success Criteria
*   Application runs via a single command: `python src/main.py`.
*   Output video is 1080x1920, 60 seconds duration.
*   Visuals have continuous movement (no static frames).
*   Audio is rich, balanced, and free of "muddy" artifacts.
*   Captions are perfectly synced.