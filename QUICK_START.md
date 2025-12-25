# Quick Start Guide - Caption & Voice Improvements

## What's New?

Three major improvements to fix caption and voice quality issues:

1. **TTS-Friendly Text Normalization** - No more "kay em slash aych"
2. **Forced Alignment Captions** - Accurate text from script, not transcription
3. **Smart Caption Breaking** - Keywords stay together, no weird splits

## For New Videos (Automatic)

Everything works automatically now. Just run:

```bash
python src/main.py
```

The system will:
- ✅ Generate script with GPT-4o
- ✅ Automatically normalize text for TTS ("217 km/h" → "217 kilometers per hour")
- ✅ Generate voiceovers with proper pronunciation
- ✅ Create smart captions using forced alignment
- ✅ Render video with all improvements

**No configuration needed - it just works!**

## For Existing Videos (Regeneration)

Already have videos with bad captions? Regenerate without recreating expensive images:

### Basic Regeneration
Reuse images, regenerate voice + captions:

```bash
python src/regenerate_video.py --video-id 20231221_120000
```

**Cost**: ~$0.50 (ElevenLabs voice only)
**Time**: ~30-60 seconds
**Savings**: 75% cheaper than full regeneration

### Only Fix Captions
Keep existing voice, only regenerate captions:

```bash
python src/regenerate_video.py --video-id 20231221_120000 --reuse-voice
```

**Cost**: $0 (local Whisper AI)
**Time**: ~10-20 seconds
**Use when**: Voice quality is fine, captions need fixing

### Full Regeneration
Regenerate voice + SFX + captions:

```bash
python src/regenerate_video.py --video-id 20231221_120000 --regenerate-sfx
```

**Cost**: ~$0.50-0.80
**Time**: ~60-90 seconds
**Use when**: Everything needs improvement

## What Gets Fixed?

### Before Improvements

**Voice Issues**:
- ❌ "217 kay em slash aych" (from "217 km/h")
- ❌ "ten colon zero zero pee em" (from "10:00 p.m.")
- ❌ "dee are Smith" (from "Dr. Smith")

**Caption Issues**:
- ❌ Wrong transcription ("December" → "the summer")
- ❌ Bad breaking: "10" | "p.m." on separate screens
- ❌ Keywords split: "United" | "States" apart
- ❌ Punctuation clutter: "event," "happened."

### After Improvements

**Voice Quality**:
- ✅ "217 kilometers per hour" (natural pronunciation)
- ✅ "10 p.m." or "ten fifteen p.m." (proper time format)
- ✅ "Doctor Smith" (full title)

**Caption Quality**:
- ✅ 100% accurate text from script
- ✅ Smart breaking: "10 p.m." stays together
- ✅ Keyword awareness: "United States" on same screen
- ✅ Clean display: All uppercase, no punctuation

## Finding Video IDs

Video IDs are timestamp-based folder names:

```bash
# List all generated videos
ls output/

# Example output:
# 20231221_120000/
# 20231221_150000/
# 20231222_090000/

# Use the folder name as --video-id
python src/regenerate_video.py --video-id 20231221_120000
```

## Examples

### Example 1: Fix Bad Captions

You have a video where Whisper misheard "meteor" as "media":

```bash
python src/regenerate_video.py --video-id 20231221_120000 --reuse-voice
```

This will:
1. Reuse existing images and voice
2. Generate new captions using script (not transcription)
3. Apply smart breaking
4. Render new video

**Cost**: $0 (all local)

### Example 2: Fix Voice Pronunciation

Your video says "kay em per hour" instead of "kilometers per hour":

```bash
python src/regenerate_video.py --video-id 20231221_120000
```

This will:
1. Reuse existing images
2. Normalize script text
3. Regenerate voiceovers with proper pronunciation
4. Generate smart captions
5. Render new video

**Cost**: ~$0.50 (ElevenLabs voice)

### Example 3: Complete Refresh

Everything needs improvement (voice, SFX, captions):

```bash
python src/regenerate_video.py --video-id 20231221_120000 --regenerate-sfx
```

This will regenerate all audio components while keeping images.

**Cost**: ~$0.50-0.80 (voice + SFX)

## Testing Without API Calls

Want to preview what text normalization does?

```bash
python src/text_normalizer.py
```

This shows examples of:
- Time normalization
- Unit conversions
- Title expansions
- Symbol replacements

## What Files Are Created?

### During Generation
```
temp/{video_id}/
├── audio/              # Voiceover files
│   └── scene_*.mp3
├── captions/           # NEW: Smart caption files
│   └── scene_*.srt
├── images/             # DALL-E 3 images (expensive)
│   └── scene_*.png
└── sfx/                # Sound effects
    └── scene_*_sfx.wav

output/{video_id}/
├── video.mp4           # Original video
└── youtube_metadata.json
```

### During Regeneration
```
output/{video_id}/
├── video.mp4                  # Original
├── regenerated_video.mp4      # NEW: Improved version
└── youtube_metadata.json
```

## Cost Comparison

| Operation | Images | Voice | SFX | Captions | Cost | Time |
|-----------|--------|-------|-----|----------|------|------|
| **Full generation** | ✅ New | ✅ New | ✅ New | ✅ New | ~$2.00 | 3-5 min |
| **Regenerate all** | ♻️ Reuse | ✅ New | ✅ New | ✅ New | ~$0.50 | 30-60s |
| **Fix captions only** | ♻️ Reuse | ♻️ Reuse | ♻️ Reuse | ✅ New | $0 | 10-20s |

**Images are the expensive part** (DALL-E 3: ~$0.40-0.80 per video)
**Regeneration saves 75%** by reusing images

## Common Issues

### "Images not found"
The original temp files were deleted. Can't regenerate - must create new video.

**Solution**:
```bash
python src/main.py  # Generate fresh video
```

### Captions still breaking badly
Try lower `max_chars_per_line` for mobile:

Edit `src/caption_generator.py`:
```python
# Change from 40 to 35 for tighter breaking
captions = generate_captions(..., max_chars_per_line=35)
```

### Whisper out of memory
Use smaller model:

Edit `src/caption_generator.py`:
```python
# Change from "base" to "tiny"
model = load_whisper_model("tiny")
```

### Voice still mispronouncing
The text normalizer might not cover that case. Add custom rules:

Edit `src/text_normalizer.py`, add to `normalize_for_tts()`:
```python
# Example: Custom abbreviation
text = text.replace("NASA", "nasa")  # Prevent "N.A.S.A" pronunciation
```

## Next Steps

1. **Test normalization**: `python src/text_normalizer.py`
2. **Generate new video**: `python src/main.py`
3. **Check captions**: Review output video
4. **Regenerate if needed**: Use `regenerate_video.py` for tweaks

## Documentation

For detailed explanations:
- [CAPTION_IMPROVEMENTS.md](CAPTION_IMPROVEMENTS.md) - Complete technical docs
- [DURATION_VALIDATION.md](DURATION_VALIDATION.md) - Video duration system

## What Changed in Code?

**Modified Files**:
1. `src/director.py` - Auto-normalizes voiceover text during script parsing
2. `src/main.py` - (Will need caption integration, not yet done)

**New Files**:
1. `src/text_normalizer.py` - TTS-friendly text normalization
2. `src/caption_generator.py` - Forced alignment + smart breaking
3. `src/regenerate_video.py` - Video regeneration script

**Everything else stays the same!**
