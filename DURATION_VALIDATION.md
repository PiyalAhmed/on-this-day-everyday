# Duration Validation System

## Problem
Previously, the system would generate expensive assets (voiceovers with ElevenLabs and images with DALL-E 3) only to discover the video was too short (<40s) or too long (>60s), wasting API costs.

## Solution: Multi-Stage Validation

### Stage 1: Script Estimation Validation (BEFORE any API calls)
**Location**: `director.py` - `generate_script()`

After GPT generates the script, we validate the estimated duration:

```python
estimated_actual = script.total_duration * 1.15  # Add 15% buffer

if script.total_duration < 40:
    raise ValueError("Script too short - will be rejected")
elif script.total_duration > 58:
    raise ValueError("Script too long - exceeds 60s limit")
```

**Thresholds**:
- ❌ **REJECT** if estimated duration < 40s (too short for performance)
- ❌ **REJECT** if estimated duration > 58s (will exceed 60s limit with voice)
- ⚠️  **WARN** if 40-45s (may underperform, but acceptable)
- ⚠️  **WARN** if 55-58s (close to limit, but acceptable)
- ✅ **OPTIMAL** if 45-55s

**Why 15% buffer?**: GPT's duration estimates are typically 10-20% shorter than actual voice generation.

### Stage 2: Auto-Retry on Validation Failure
**Location**: `main.py` - `generate_video()`

If Stage 1 validation fails, automatically retry script generation up to 3 times:

```python
MAX_SCRIPT_ATTEMPTS = 3

for attempt in range(1, MAX_SCRIPT_ATTEMPTS + 1):
    try:
        script = self.director.generate_script(specific_event)
        break  # Success!
    except ValueError as e:
        if attempt < MAX_SCRIPT_ATTEMPTS:
            logger.warning(f"Attempt {attempt} failed: {e}")
            logger.info(f"Regenerating script...")
            continue
        else:
            raise  # Give up after 3 attempts
```

**Cost Savings**: Only GPT-4o calls (cheap) are retried, not ElevenLabs or DALL-E.

### Stage 3: Actual Voice Duration Validation (BEFORE image generation)
**Location**: `main.py` - after voiceover generation

After generating voiceovers (ElevenLabs cost already incurred), validate actual duration before the most expensive step (DALL-E 3):

```python
total_voice_duration = sum(actual_scene_durations)

if total_voice_duration < 40:
    raise ValueError("Voiceover too short - aborting before image generation")
elif total_voice_duration > 60:
    raise ValueError("Voiceover too long - aborting before image generation")
```

**Thresholds**:
- ❌ **ABORT** if actual voice < 40s (saves DALL-E 3 costs)
- ❌ **ABORT** if actual voice > 60s (saves DALL-E 3 costs)
- ⚠️  **WARN** if 40-45s or 58-60s (but continue)
- ✅ **OPTIMAL** if 45-58s

**Cost Savings**: Prevents ~$0.40-0.80 in DALL-E 3 costs per failed video.

## Duration Targets

### YouTube Shorts Constraints
- **Hard limit**: 60 seconds maximum
- **Minimum for performance**: 40 seconds (shorter videos underperform)
- **Sweet spot**: 50-55 seconds (optimal retention)

### System Targets
1. **GPT Script Estimate**: 48-55 seconds
   - Accounts for voice being 10-20% longer than estimate

2. **Actual Voiceover**: 45-58 seconds
   - Leaves 2s buffer for ending fade
   - Final video: 47-60 seconds (with 2s ending buffer)

3. **Final Video**: 47-60 seconds
   - Voiceover + 2s ending buffer where BGM continues after voice ends

## Updated GPT Prompt

The system prompt now explicitly tells GPT:

```
DURATION REQUIREMENTS (CRITICAL - READ CAREFULLY):
- Target: 48-55 seconds of TOTAL estimated script duration
- This is CRITICAL: Scripts under 40s will be REJECTED, over 58s will be REJECTED
- Your estimates should be conservative - actual voice is usually 10-20% longer
- Each scene: estimate 4-6 seconds per scene (typical for dense, fact-rich content)
- DO NOT pad scenes to hit duration - maintain information density
- If the story needs more time to be complete, use MORE scenes
- If the story is naturally shorter, that's OK as long as it's above 48s total
```

## Benefits

1. **Cost Savings**:
   - Catches bad scripts before any expensive API calls
   - Auto-retry only uses cheap GPT-4o calls
   - Prevents wasted DALL-E 3 costs (~$0.40-0.80 per video)
   - Prevents wasted ElevenLabs costs (but only on retry logic)

2. **Quality Assurance**:
   - Ensures all videos meet YouTube Shorts constraints
   - Maintains optimal duration for viewer retention
   - No manual intervention needed for retries

3. **Transparent Logging**:
   - Clear feedback on why scripts are rejected
   - Shows estimated vs actual duration comparison
   - Warns when duration is borderline but acceptable

## Example Output

```
[INFO] Script generation attempt 1/3
[WARNING] Attempt 1 failed: ❌ SCRIPT TOO SHORT: Estimated 38s (likely ~44s actual). This will be rejected...
[INFO] Regenerating script (attempt 2/3)...
[INFO] Script generation attempt 2/3
[INFO] ✓ Script validated successfully on attempt 2
[INFO] Total voice duration: 52.3s (estimated was 48s)
[INFO] ✓ Voice duration 52.3s is in optimal range (45-58s)
```

## Testing

Test the validation with:

```bash
# Preview script quality and duration estimates
python src/test_prompts_preview.py

# Generate a full video (will auto-retry if needed)
python src/main.py
```

The system will automatically handle duration issues and retry as needed.
