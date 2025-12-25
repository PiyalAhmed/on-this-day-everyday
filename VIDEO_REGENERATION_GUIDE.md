# Video Regeneration Guide

## Quick Reference

### Regenerate Video with All Improvements

```bash
python src/rerender_with_captions.py --video-id "24 Dec 2025"
```

**What it does**:
- ✅ Keeps existing images (NO DALL-E cost)
- ✅ Keeps existing BGM and SFX
- ✅ Regenerates voices with normalized text (ElevenLabs cost ~$0.10-0.20)
- ✅ Generates smart captions with forced alignment
- ✅ Re-renders complete video

**Cost**: ~$0.10-0.20 (only ElevenLabs for 9 scenes)
**Time**: ~3-5 minutes
**Output**: `output/{video_id}/IMPROVED_{original_name}.mp4`

### Generate New Video with All Improvements

```bash
python src/main.py
```

**What it does**:
- ✅ Everything from scratch
- ✅ Text normalization (automatic)
- ✅ Smart captions (automatic)

**Cost**: ~$2.00 (DALL-E + ElevenLabs + TangoFlux)
**Time**: ~5-10 minutes

## Files Overview

### Main Pipeline
- `src/main.py` - Full video generation (integrated with all improvements)

### Improvement Tools
- `src/text_normalizer.py` - TTS-friendly text normalization
- `src/caption_generator.py` - Forced alignment caption generation
- `src/rerender_with_captions.py` - Video regeneration tool ⭐ NEW

### Testing Tools
- `src/regenerate_captions.py` - Caption-only regeneration (SRT files)
- `src/test_prompts_preview.py` - Preview script without generating

## What's Integrated

### Automatic (No Manual Work)

1. **Text Normalization** ([src/director.py](src/director.py:23,122-124))
   - Applied during script generation
   - All voiceover text is TTS-friendly

2. **Smart Caption Generation** ([src/main.py](src/main.py:181-221))
   - Applied during video generation
   - Forced alignment with keyword awareness

3. **Uppercase Captions** ([src/caption_generator.py](src/caption_generator.py:92-102))
   - All captions converted to uppercase
   - Punctuation removed automatically

## Improvements Applied

### Before
```
Script: "At 10:00 p.m., winds reached 217 km/h."
Voice: "at ten colon zero zero pee em, winds reached two seventeen kay em per hour"
Captions: "at 10:00" | "p.m., winds" | "reached 217" | "km/h."
```

### After
```
Script: "At 10 p.m., winds reached 217 kilometers per hour."
Voice: "at ten p.m., winds reached two seventeen kilometers per hour"
Captions: "AT 10 PM" | "WINDS REACHED" | "217 KILOMETERS" | "PER HOUR"
```

## Usage Examples

### Example 1: Fix Last Video

You have a video with bad pronunciation and captions:

```bash
# Regenerate with all improvements
python src/rerender_with_captions.py --video-id "24 Dec 2025"

# Output: output/24 Dec 2025/IMPROVED_*.mp4
# Cost: ~$0.15 (9 scenes × ElevenLabs)
# Time: ~3-5 minutes
```

### Example 2: Generate New Video

You want a fresh video with all improvements:

```bash
# Full generation with improvements
python src/main.py

# Everything automatic:
# - Text normalization ✅
# - Smart captions ✅
# - Professional quality ✅
```

### Example 3: Just Test Captions

You want to see what captions would look like:

```bash
# Generate SRT files only (if temp audio exists)
python src/regenerate_captions.py --video-id "24 Dec 2025"

# Output: output/24 Dec 2025/captions/*.srt
# Cost: $0 (local Whisper)
# Time: ~10-20 seconds
```

## Requirements

### For Video Regeneration

**Required temp files**:
- `temp/scene_*.png` - All scene images
- `temp/bgm_generated.wav` - Background music

**Optional temp files**:
- `temp/sfx_scene_*.wav` - Sound effects (will use if available)

**What gets regenerated**:
- Voice files (with normalized text)
- Captions (with forced alignment)
- Final mixed audio
- Complete video

### For New Generation

All temp files are created fresh - no requirements.

## Cost Breakdown

| Operation | Images | Voice | BGM | SFX | Captions | Total |
|-----------|--------|-------|-----|-----|----------|-------|
| **Full generation** | $0.80 | $0.18 | $0.50 | $0.50 | $0 | **~$2.00** |
| **Regeneration** | Reuse | $0.18 | Reuse | Reuse | $0 | **~$0.18** |
| **Caption only** | Reuse | Reuse | Reuse | Reuse | $0 | **$0** |

**Savings**: 91% cost reduction when regenerating!

## Troubleshooting

### "Missing temp files"

**Problem**: Temp files were cleaned up

**Solution**:
- If temp files exist: Use `rerender_with_captions.py`
- If temp files missing: Use `main.py` for fresh generation

### "Voice still mispronouncing X"

**Problem**: Text normalizer doesn't cover edge case

**Solution**: Add custom rule to `src/text_normalizer.py`:

```python
# In normalize_for_tts() function
text = text.replace("NASA", "nasa")  # Prevent "N.A.S.A"
text = text.replace("COVID", "covid")  # Prevent "C.O.V.I.D"
```

### "Captions breaking wrong"

**Problem**: Keyword pair not recognized

**Solution**: Add to `src/caption_generator.py`:

```python
# In is_keyword_pair() function
common_pairs = [
    ('your', 'custom'),  # Add your pair here
    # ...existing pairs...
]
```

## Output Files

### After Regeneration

```
output/24 Dec 2025/
├── The_Cyclone_That_Almost_Erased_Darwin.mp4    # Original
├── IMPROVED_video.mp4                            # NEW: With improvements
├── The_Cyclone_That_Almost_Erased_Darwin.json   # Metadata
└── captions/                                      # NEW: SRT files
    ├── scene_1.srt
    ├── scene_2.srt
    └── ...
```

### Temp Files (After Regeneration)

```
temp/
├── scene_*.png              # Reused (existing)
├── bgm_generated.wav        # Reused (existing)
├── sfx_scene_*.wav          # Reused (existing)
├── voice_scene_*.mp3        # NEW (regenerated)
├── voice_concatenated.wav   # NEW (regenerated)
└── final_audio.wav          # NEW (regenerated)
```

## Best Practices

### When to Regenerate

Use `rerender_with_captions.py` when:
- ✅ You have temp files from recent generation
- ✅ Voice pronunciation needs fixing
- ✅ Captions need improvement
- ✅ You want to save 91% cost

### When to Generate Fresh

Use `main.py` when:
- ✅ Temp files are gone
- ✅ You want different images
- ✅ You want different script/topic
- ✅ Starting completely new video

### Preserving Temp Files

If you want to regenerate later, **don't run main.py** (it cleans temp).

To preserve temp files for multiple regenerations:
1. Back up temp directory: `cp -r temp temp_backup`
2. Regenerate as needed
3. Restore if needed: `cp -r temp_backup temp`

## Next Steps

1. **Wait for regeneration to complete** (~3-5 min)
2. **Check the output**: `output/24 Dec 2025/IMPROVED_*.mp4`
3. **Compare with original** to see improvements
4. **Generate new videos** with `main.py` for full integration

## Summary

**What You Have Now**:
- ✅ Automatic text normalization in main pipeline
- ✅ Automatic smart captions in main pipeline
- ✅ Video regeneration tool for existing videos
- ✅ Caption-only tool for quick testing

**Everything is ready to use!** 🎉
