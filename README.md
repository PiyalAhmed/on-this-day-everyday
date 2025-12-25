# Chronos: Automated Studio-Grade History Shorts Generator

Fully automated Python application that produces studio-quality YouTube Shorts (9:16 vertical) with the "On This Day" dark history theme.

## Features

- **AI Script Generation**: GPT-4o generates dramatic historical scripts in TOON format
- **TTS-Friendly Normalization**: Automatic text conversion for natural pronunciation ("217 km/h" → "217 kilometers per hour")
- **Cinematic Visuals**: DALL-E 3 generates vertical images with Ken Burns animation
- **Professional Audio**: MusicGen-Large for BGM, ElevenLabs for narration
- **Smart Captions**: Forced alignment with keyword-aware breaking (no transcription errors)
- **Film Look**: Vignette, film grain overlays, and color grading
- **Apple Silicon Optimized**: MPS acceleration for local inference
- **Video Regeneration**: Reuse expensive images, fix captions/voice without full regeneration

## Requirements

- **macOS** (optimized for Apple Silicon M-series)
- **Python 3.10+**
- **ffmpeg** (`brew install ffmpeg`)
- **API Keys**:
  - OpenAI (GPT-4o + DALL-E 3)
  - ElevenLabs (voice synthesis)

## Quick Start

### 1. Install Dependencies

```bash
cd chronous
pip install -r requirements.txt
```

### 2. Configure API Keys

Set environment variables:
```bash
export OPENAI_API_KEY="your-openai-key"
export ELEVENLABS_API_KEY="your-elevenlabs-key"
```

Or edit `config.yaml` directly.

### 3. Add Assets (Optional but Recommended)

See the README files in each asset folder:
- `assets/sfx/README.md` - Sound effects
- `assets/overlays/README.md` - Film grain and vignette
- `assets/fonts/README.md` - Caption fonts

### 4. Run

```bash
# Generate video for today's historical event
python src/main.py

# Generate video for a specific event
python src/main.py --event "The sinking of the Titanic"

# Test script generation only (no video)
python src/main.py --dry-run
```

## Output

Videos are saved to `output/YYYY-MM-DD.mp4` with:
- Resolution: 1080x1920 (9:16 vertical)
- Duration: ~60 seconds
- Frame rate: 30fps
- Audio: AAC 192kbps stereo

## Project Structure

```
chronous/
├── assets/
│   ├── sfx/           # Sound effects by category
│   ├── overlays/      # Film grain, vignette
│   └── fonts/         # Caption fonts
├── output/            # Final rendered videos
├── temp/              # Temporary files (auto-cleaned)
├── src/
│   ├── main.py        # Entry point
│   ├── director.py    # GPT-4o script generation
│   ├── audio_engine.py # MusicGen, ElevenLabs, mixing
│   ├── visual_engine.py # DALL-E 3, Ken Burns effects
│   ├── editor.py      # MoviePy compositing, captions
│   └── utils.py       # Config, logging, utilities
├── config.yaml        # Configuration
└── requirements.txt   # Python dependencies
```

## Configuration

All settings are in `config.yaml`:

- **API settings**: Models, voice IDs, quality settings
- **Audio levels**: Voice, BGM, SFX volume balance
- **Visual settings**: Ken Burns zoom, color grading
- **Caption styling**: Font, colors, positioning

## Pipeline Overview

1. **Director** queries GPT-4o for a historical event and generates a TOON script
2. **Audio Engine** generates BGM (MusicGen) and voiceovers (ElevenLabs)
3. **Visual Engine** generates images (DALL-E 3) and applies Ken Burns
4. **Editor** composites everything with captions and renders final video

## Troubleshooting

### MusicGen Memory Issues
If MusicGen crashes with OOM errors, the system retries 3 times. You can reduce duration in `config.yaml`:
```yaml
audio:
  musicgen:
    duration: 45  # Reduce from 60
```

### DALL-E Content Filter
If prompts are rejected, the Director automatically sanitizes and retries.

### Missing Assets
The system gracefully handles missing assets:
- No SFX: Scenes play without sound effects
- No overlays: Basic video without film look
- No font: Falls back to system font

## License

MIT License
