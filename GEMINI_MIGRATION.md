# Gemini API Migration Complete

## Summary

Successfully migrated Chronous from OpenAI to Google Gemini API with dual-provider support.

## Changes Made

### 1. API Configuration ([config.yaml](config.yaml))

**Added Dual Provider Support:**
```yaml
api:
  # Choose your AI provider: "openai" or "gemini"
  provider: "gemini"  # Switch between "openai" and "gemini"

  openai:
    api_key: "${OPENAI_API_KEY}"
    model: "gpt-4o"
    dalle_model: "dall-e-3"
    dalle_size: "1024x1792"  # Vertical for YouTube Shorts
    dalle_quality: "hd"

  gemini:
    api_key: "${GEMINI_API_KEY}"
    model: "models/gemini-3-flash-preview"  # Gemini 3 Flash for text generation
    imagen_model: "gemini-3-pro-image-preview"  # Nano Banana Pro 3 for image generation
```

### 2. Script Generation ([src/director.py](src/director.py))

**Key Changes:**
- Added conditional provider initialization based on `config.api.provider`
- Implemented `use_gemini` flag for runtime provider detection
- Updated `_call_gpt()` to support both OpenAI and Gemini APIs
- Added Gemini response filtering to skip `thought_signature` parts
- Improved TOML parsing to handle Gemini formatting quirks
- **Critical Fix**: Adjusted duration estimation multiplier from 1.15x to 2.3x
- Updated prompts to request 20-25s estimated duration (becomes ~46-58s actual)

**Provider Detection:**
```python
if config.api.provider == "gemini":
    from google import genai
    self.genai_client = genai.Client(api_key=config.api.gemini_api_key)
    self.gemini_model = config.api.gemini_model
    self.use_gemini = True
else:  # openai
    from openai import OpenAI
    self.client = OpenAI(api_key=config.api.openai_api_key)
    self.use_gemini = False
```

**TOML Parsing Improvements:**
- Removes markdown code fences (```toml, ```)
- Fixes malformed `[[scenes]]` table headers
- Saves debug output to `temp/debug_toml.txt` for inspection

### 3. Image Generation ([src/visual_engine.py](src/visual_engine.py))

**Key Changes:**
- Added conditional provider initialization
- Updated `_generate_image_api()` to support both DALL-E and Gemini
- **Critical Fix**: Changed from `part.as_image()` to direct `part.inline_data.data` access
- Both providers resize to exact 1080x1920 for YouTube Shorts

**Gemini Image Handling:**
```python
# Get the image bytes directly from inline_data
image_data = part.inline_data.data

# Convert bytes to PIL Image
image = Image.open(io.BytesIO(image_data))

# Resize to exact dimensions (1080x1920)
image = image.resize((1080, 1920), Image.Resampling.LANCZOS)
```

### 4. Dependencies ([requirements.txt](requirements.txt))

**Updated:**
```txt
# Core AI APIs (Choose provider in config.yaml)
openai>=1.0.0
google-genai>=1.0.0  # NEW: Replaced deprecated google.generativeai
elevenlabs>=1.0.0

# Video Processing
numpy>=1.24.0,<2.0.0  # NumPy 2.x breaks moviepy/cv2 compatibility
```

### 5. Configuration Loading ([src/utils.py](src/utils.py))

**Updated APIConfig:**
```python
@dataclass
class APIConfig:
    provider: str  # "openai" or "gemini"
    # OpenAI fields
    openai_api_key: str
    openai_model: str
    dalle_model: str
    dalle_size: str
    dalle_quality: str
    # Gemini fields
    gemini_api_key: str
    gemini_model: str
    imagen_model: str
    # ...
```

### 6. Cleanup

**Removed unused scripts:**
- All `test_*.py` files from root and src/
- All `regenerate_*.py` files from root and src/
- Old caption generators: `caption_generator.py`, `professional_caption_generator.py`, `simple_caption_generator.py`
- Utility: `text_normalizer.py`
- Pipeline helpers: `rerender_with_captions.py`, `resume_pipeline.py`

**Kept essential files:**
- [src/main.py](src/main.py) - Main video generation pipeline
- [src/upload_latest.py](src/upload_latest.py) - YouTube upload
- [src/studio_caption_generator.py](src/studio_caption_generator.py) - Studio-quality captions with Whisper
- Core modules: `director.py`, `visual_engine.py`, `audio_engine.py`, `editor.py`, `utils.py`, `fact_checker.py`
- Web dashboard: `src/web/` (for YouTube OAuth and upload management)

## Usage

### Generate Video
```bash
# Generate video for today's date
python3 src/main.py

# Generate video for a specific date (e.g., December 20)
python3 src/main.py --date "12-20"

# Generate video for a specific event
python3 src/main.py --event "Titanic sinks"

# Dry run (generate script only, no video)
python3 src/main.py --dry-run
```

### Upload Latest Video
```bash
# Upload latest video from any folder
python3 src/upload_latest.py

# Upload latest video from specific date folder
python3 src/upload_latest.py --folder 2025-12-20
```

### Switch Between Providers
Edit `config.yaml` and change:
```yaml
api:
  provider: "gemini"  # or "openai"
```

## Quality Features Maintained

✅ **Studio-Quality Captions** - Whisper word-level timestamps for perfect speech sync
✅ **Ken Burns Animation** - Dynamic zoom/pan on all images
✅ **Professional Color Grading** - Cinematic contrast and brightness
✅ **TTS-Friendly Scripts** - AI generates natural voiceover text
✅ **Fact-Checked Content** - Wikipedia verification for all historical events
✅ **Dual Provider Support** - Switch between OpenAI and Gemini via config

## Technical Notes

### Gemini Models Used

1. **Text Generation**: `models/gemini-3-flash-preview`
   - Fast, cost-effective for script generation
   - Optimized for viral YouTube Shorts content
   - **Important**: Duration estimates are 2-2.5x shorter than actual

2. **Image Generation**: `gemini-3-pro-image-preview` (Nano Banana Pro 3)
   - High-quality vertical images (9:16 aspect ratio)
   - Automatic resize to 1080x1920 for YouTube Shorts
   - Response format: inline_data.data (raw bytes)

### Duration Estimation Issue

Gemini significantly underestimates script duration compared to actual voice generation:
- **Estimated**: 20-25 seconds
- **Actual**: 46-58 seconds (2.3x multiplier)
- **Solution**: Prompt asks for ultra-concise 20-25s scripts, validation uses 2.3x buffer

### API Compatibility

The migration maintains the same workflow:
1. Gemini/OpenAI generates TTS-friendly script
2. ElevenLabs speaks it naturally
3. Whisper analyzes speech timing
4. Gemini/DALL-E generates cinematic images
5. Editor assembles with perfect caption sync

### TOML Parsing Challenges

Gemini 3 Flash sometimes generates malformed TOML:
- **Issue**: `[[scenes]]` table headers not on separate lines
- **Issue**: Markdown code fences in response
- **Solution**: Added cleaning pipeline in `parse_toon()`
- **Debug**: Raw TOML saved to `temp/debug_toml.txt`

## Cost Comparison

- **OpenAI (GPT-4o + DALL-E 3)**: ~$2.00 per video
- **Gemini (3 Flash + Nano Banana Pro 3)**: Significantly lower cost

## Status: PRODUCTION READY ✅

All components migrated and tested. The pipeline supports both providers with seamless switching.

## Known Issues

1. **Gemini Duration Estimation**: Requires 2.3x multiplier (vs OpenAI's 1.15x)
2. **NumPy Version**: Must use <2.0 for moviepy/cv2 compatibility
3. **Python 3.9 EOL**: Consider upgrading to Python 3.10+

## Migration Steps for Other Projects

1. Add dual provider config to `config.yaml`
2. Update utils.py to load both provider configs
3. Add conditional initialization in modules that use AI APIs
4. Implement provider-specific API call logic
5. Test both providers thoroughly
6. Adjust validation/estimation logic per provider characteristics
