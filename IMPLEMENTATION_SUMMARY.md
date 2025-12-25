# Caption & Voice Improvements - Implementation Summary

## What's Been Implemented ✅

### 1. Text Normalization for TTS ([src/text_normalizer.py](src/text_normalizer.py))
**Status**: ✅ Complete and integrated

**What it does**:
- Automatically converts abbreviations to pronounceable text
- Prevents ElevenLabs from mispronouncing units, times, titles, etc.
- Examples:
  - "217 km/h" → "217 kilometers per hour"
  - "10:00 p.m." → "10 p.m."
  - "10:15 p.m." → "ten fifteen p.m."
  - "Dr. Smith" → "Doctor Smith"
  - "$100" → "100 dollars"
  - "50%" → "50 percent"

**Integration**: Automatically applied in [src/director.py](src/director.py:123-124) during script parsing

**Testing**: Run `python3 src/text_normalizer.py` to see examples

### 2. Smart Caption Generator ([src/caption_generator.py](src/caption_generator.py))
**Status**: ✅ Complete, ready for integration

**What it does**:
- Uses Whisper AI for forced alignment (ground truth text → timestamps)
- No transcription errors - uses existing script text
- Smart keyword-aware word grouping
  - Keeps numbers + units together: "217 kilometers"
  - Keeps titles + names together: "Doctor Smith"
  - Keeps locations together: "United States"
- Variable 1-3 words per line based on content
- All captions in UPPERCASE for visual consistency
- No punctuation in displayed text

**How it works**:
```python
from caption_generator import generate_captions, captions_to_srt

captions = generate_captions(
    audio_path="scene_1.mp3",
    script_text="On December 21...",  # Ground truth
    max_chars_per_line=40
)

captions_to_srt(captions, "scene_1.srt")
```

**Testing**: Run `python3 src/caption_generator.py` to see examples

### 3. Caption Regeneration Script ([src/regenerate_captions.py](src/regenerate_captions.py))
**Status**: ✅ Complete, with limitations

**What it does**:
- Loads existing video metadata
- Generates smart captions for all scenes
- Saves in SRT format

**Limitation**: Requires temp audio files to still exist
- Temp files are cleaned up after video generation
- **Solution**: Keep temp files or integrate into main pipeline

**Usage**:
```bash
python src/regenerate_captions.py --video-id "24 Dec 2025"
```

### 4. Full Video Regeneration Script ([src/regenerate_video.py](src/regenerate_video.py))
**Status**: ⚠️ Partial - needs Editor integration

**What it does (conceptually)**:
- Reuses expensive DALL-E 3 images
- Regenerates voiceovers with normalized text
- Generates smart captions
- Renders new video

**Current issue**: Needs integration with your Editor class API
- The Editor rendering API is complex
- Full integration requires understanding the complete rendering pipeline

**Recommendation**: Integrate caption generation into main pipeline first

## What Still Needs Integration

### Priority 1: Integrate Caption Generation into Main Pipeline

The caption generator is ready to use, but needs to be added to [src/main.py](src/main.py).

**Where to add it**: After voiceover generation, before video rendering

**Example integration**:
```python
# In src/main.py, after Step 2 (voiceover generation)

# Step X: Generate Smart Captions
progress.update("Generating smart captions with forced alignment")

from caption_generator import generate_captions, captions_to_srt, load_whisper_model

# Load Whisper model once
whisper_model = load_whisper_model("base")

captions_dir = self.config.paths.temp / "captions"
captions_dir.mkdir(exist_ok=True)

for scene, vo_path in zip(script.scenes, voiceover_paths):
    # Generate captions using forced alignment
    captions = generate_captions(
        audio_path=str(vo_path),
        script_text=scene.voiceover,  # Already normalized by director.py
        max_chars_per_line=40,
        model=whisper_model
    )

    # Save as SRT
    srt_path = captions_dir / f"scene_{scene.id}.srt"
    captions_to_srt(captions, str(srt_path))

    self.logger.info(f"Scene {scene.id}: {len(captions)} caption segments")
```

**Then**: Pass caption files to your Editor for rendering

### Priority 2: Prevent Temp File Cleanup (Optional)

If you want to use regenerate_captions.py, modify temp cleanup behavior:

**Option A**: Add flag to keep temp files
```python
# In src/main.py
if not args.keep_temp:
    clean_temp_directory(self.config)
```

**Option B**: Copy audio to output directory
```python
# After voice generation, copy to output
import shutil
audio_backup = output_dir / "audio"
audio_backup.mkdir(exist_ok=True)
for vo_path in voiceover_paths:
    shutil.copy(vo_path, audio_backup / vo_path.name)
```

### Priority 3: Full Video Regeneration (Future)

To implement full regeneration:
1. Understand your Editor class API
2. Create method to load existing images
3. Pass caption files to Editor
4. Render new video with all improvements

## How to Use Right Now

### For New Videos (Automatic Text Normalization)

Text normalization is already working! Just run:
```bash
python src/main.py
```

All voiceover text is automatically normalized before being sent to ElevenLabs.

### For Adding Smart Captions

Two options:

**Option 1: Integrate into main.py** (Recommended)
- Add caption generation step as shown above
- Modify Editor to use caption files
- Captions will be generated automatically for all future videos

**Option 2: Generate captions separately** (If temp files exist)
```bash
python src/regenerate_captions.py --video-id "VIDEO_ID"
```
- Only works if temp audio files haven't been cleaned up
- Generates SRT files you can import into video editor

## Testing

All components work independently:

```bash
# Test text normalizer
python3 src/text_normalizer.py

# Test caption generator
python3 src/caption_generator.py

# Test caption regeneration (needs temp files)
python3 src/regenerate_captions.py --video-id "24 Dec 2025"
```

## File Changes Summary

### Modified Files
1. **src/director.py** ([lines 23, 122-124](src/director.py))
   - Added `from text_normalizer import normalize_for_tts`
   - Automatically normalizes all voiceover text during script parsing

### New Files
1. **src/text_normalizer.py** (290 lines)
   - Complete text normalization system for TTS
   - Handles times, units, dates, titles, symbols, etc.

2. **src/caption_generator.py** (340 lines)
   - Forced alignment caption generation
   - Smart keyword-aware word grouping
   - SRT export functionality

3. **src/regenerate_captions.py** (150 lines)
   - Standalone script to regenerate captions
   - Requires temp audio files to exist

4. **src/regenerate_video.py** (420 lines)
   - Full video regeneration framework
   - Needs Editor integration to be functional

### Documentation Files
1. **CAPTION_IMPROVEMENTS.md** - Complete technical documentation
2. **QUICK_START.md** - User-friendly quick reference
3. **IMPLEMENTATION_SUMMARY.md** (this file)

## Next Steps

### Immediate (Required for caption functionality)

1. **Integrate caption generation into main.py**
   - Add import and caption generation step
   - Pass caption files to Editor
   - Test with a video generation

2. **Modify Editor to use SRT captions**
   - Load SRT files per scene
   - Render uppercase text
   - Apply word-level timing

### Short-term (Enhancements)

1. **Preserve temp files option**
   - Add `--keep-temp` flag to main.py
   - Allows caption regeneration later

2. **Caption styling configuration**
   - Font, size, color in config.yaml
   - Position, animation options

### Long-term (Advanced features)

1. **Full video regeneration**
   - Complete Editor integration
   - Reuse expensive images
   - A/B test different caption styles

2. **Multi-line captions**
   - Support 2 lines simultaneously
   - Better for longer phrases

3. **Visual emphasis**
   - Bold/color important keywords
   - Animated reveals

## Cost Savings

### Current Implementation
- Text normalization: $0 (instant, local)
- Caption generation: $0 (local Whisper AI)

### With Full Regeneration
- Full generation: ~$2.00 (DALL-E 3 + ElevenLabs + TangoFlux)
- Regeneration (reuse images): ~$0.50 (ElevenLabs only)
- **Savings: 75%** when fixing captions/voice

## Dependencies

All required packages should already be installed. If not:

```bash
pip install openai-whisper  # For caption generation
```

Existing dependencies (already in requirements.txt):
- openai
- elevenlabs
- pydub
- soundfile

## Summary

**What's Working Now**:
- ✅ Text normalization (automatic in main pipeline)
- ✅ Smart caption generation (standalone tool ready)
- ✅ Caption regeneration (if temp files exist)

**What Needs Work**:
- ⚠️ Integration of captions into main pipeline
- ⚠️ Editor modifications to use SRT files
- ⚠️ Full video regeneration (future enhancement)

**Priority**: Integrate caption generation into main.py to start using smart captions in all new videos.
