#!/usr/bin/env python3
"""
Test MusicGen using Meta's AudioCraft library directly.
This might be faster than the HuggingFace transformers wrapper.

First install: pip install audiocraft
"""

import sys
import time
from pathlib import Path

def test_audiocraft():
    print("="*60)
    print("Testing AudioCraft (Meta's official MusicGen)")
    print("="*60)

    try:
        from audiocraft.models import MusicGen
        from audiocraft.data.audio import audio_write
    except ImportError:
        print("\nAudioCraft not installed. Install with:")
        print("  pip install audiocraft")
        return False

    import torch

    # Check device
    if torch.backends.mps.is_available():
        device = "mps"
    else:
        device = "cpu"

    print(f"Device: {device}")
    print(f"PyTorch: {torch.__version__}")

    # Load model
    print("\nLoading MusicGen-small...")
    start_load = time.time()

    model = MusicGen.get_pretrained('small')
    model.set_generation_params(duration=10)  # 10 seconds

    load_time = time.time() - start_load
    print(f"Model loaded in {load_time:.1f}s")

    # Generate
    prompt = "Somber, orchestral strings, emotional, cinematic"
    print(f"\nGenerating: '{prompt}'")

    start_gen = time.time()

    wav = model.generate([prompt])

    gen_time = time.time() - start_gen
    print(f"Generation completed in {gen_time:.1f}s")
    print(f"Real-time factor: {gen_time / 10:.1f}x")

    # Save
    output_path = Path(__file__).parent / "test_audiocraft_output"
    audio_write(str(output_path), wav[0].cpu(), model.sample_rate, strategy="loudness")

    print(f"\nSaved to: {output_path}.wav")
    print("\n" + "="*60)
    print("SUCCESS!")
    print("="*60)

    return True

if __name__ == "__main__":
    success = test_audiocraft()
    sys.exit(0 if success else 1)
