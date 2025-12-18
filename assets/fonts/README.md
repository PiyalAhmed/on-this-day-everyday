# Caption Fonts

This folder contains font files for caption rendering.

## Required Font

### Montserrat-ExtraBold.ttf
- **Family**: Montserrat
- **Weight**: ExtraBold (800)
- **Purpose**: Main caption text
- **Download**: https://fonts.google.com/specimen/Montserrat

## Installation

1. Download Montserrat font family from Google Fonts
2. Extract the ZIP file
3. Copy `Montserrat-ExtraBold.ttf` to this folder

## Alternative Fonts

If you prefer a different look, you can use any TTF font:

1. Place the font file in this folder
2. Update `config.yaml`:
   ```yaml
   captions:
     font: "YourFont.ttf"
   ```

## Recommended Caption Fonts

- **Montserrat ExtraBold** - Default, clean and bold
- **Bebas Neue** - Tall, condensed, dramatic
- **Oswald Bold** - Alternative to Montserrat
- **Anton** - Very bold, YouTube popular
- **Impact** - Classic meme/video text

## Font Requirements

- Format: TTF or OTF
- Weight: Bold or ExtraBold recommended
- Style: Sans-serif for readability
- License: Check usage rights for commercial content

## Fallback

If no font is provided, the system falls back to:
1. Helvetica (macOS system font)
2. PIL default font (last resort)

For best caption quality, always provide a custom font.
