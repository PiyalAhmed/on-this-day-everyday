# Visual Overlays

This folder contains overlay assets for the cinematic film look.

## Required Files

### film_grain.mp4
- **Purpose**: Adds authentic film texture to the video
- **Resolution**: 1080x1920 or 4K
- **Format**: MP4 with transparency (ProRes 4444) or black background
- **Duration**: 5-10 seconds (will be looped)
- **Content**: Film grain, dust, scratches

**Blend Mode**: Screen/Overlay at 15% opacity

### vignette.png
- **Purpose**: Darkens corners for cinematic focus
- **Resolution**: 1080x1920
- **Format**: PNG with transparency (RGBA)
- **Content**: Transparent center, dark/black edges

## Creating Custom Overlays

### Film Grain
1. Record/find vintage film grain footage
2. Convert to black and white
3. Export at target resolution
4. Ensure seamless looping

### Vignette
1. Create new image (1080x1920)
2. Add radial gradient: transparent center to black edges
3. Adjust falloff for desired effect
4. Export as 32-bit PNG with alpha

## Free Resources

1. **Film Grain**:
   - Premium Beat - Free film grain overlays
   - Motion Array - Vintage film effects
   - Search "film grain overlay" on YouTube (download with yt-dlp)

2. **Vignette**:
   - Create in Photoshop/GIMP
   - Download from FilterGrade or similar

## Note

If overlays are missing, the system will:
- Skip film grain effect
- Generate a programmatic vignette (less customizable)

For best results, provide both overlay files.
