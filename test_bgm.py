#!/usr/bin/env python3
"""
Test script for BGM generation only.
Tests MusicGen without calling any other APIs.
"""

import sys
import time
import threading
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

import torch
import numpy as np


def test_musicgen():
    """Test MusicGen generation directly."""

    print("=" * 60)
    print("MUSICGEN TEST")
    print("=" * 60)

    # Check device
    # NOTE: MusicGen runs FASTER on CPU than MPS on Apple Silicon
    # MPS has poor performance with this architecture
    device = torch.device("cpu")
    print(f"Using device: CPU (MPS is slower for MusicGen)")

    # Test parameters
    model_name = "facebook/musicgen-small"  # Start with small for testing
    duration = 10  # Short duration for testing
    prompt = "Somber, orchestral strings, emotional, cinematic"

    print(f"\nModel: {model_name}")
    print(f"Duration: {duration}s")
    print(f"Prompt: {prompt}")
    print()

    # Load model
    print("Loading MusicGen model...")
    start_load = time.time()

    from transformers import AutoProcessor, MusicgenForConditionalGeneration

    processor = AutoProcessor.from_pretrained(model_name)
    model = MusicgenForConditionalGeneration.from_pretrained(
        model_name,
        torch_dtype=torch.float32,
    )

    print(f"Moving model to {device}...")
    model = model.to(device)
    model.eval()

    load_time = time.time() - start_load
    print(f"Model loaded in {load_time:.1f}s")

    # Prepare inputs
    print("\nPreparing inputs...")
    inputs = processor(
        text=[prompt],
        padding=True,
        return_tensors="pt",
    )
    inputs = {k: v.to(device) for k, v in inputs.items()}

    # Calculate tokens
    sample_rate = model.config.audio_encoder.sampling_rate
    max_new_tokens = int(duration * 50)
    print(f"Sample rate: {sample_rate}")
    print(f"Max new tokens: {max_new_tokens}")

    # Progress monitor thread
    generation_done = False
    start_gen = time.time()

    def progress_monitor():
        while not generation_done:
            elapsed = time.time() - start_gen
            print(f"  Generating... {elapsed:.0f}s elapsed")
            time.sleep(10)

    monitor_thread = threading.Thread(target=progress_monitor, daemon=True)
    monitor_thread.start()

    # Generate
    print(f"\nStarting generation ({max_new_tokens} tokens)...")

    try:
        with torch.no_grad():
            audio_values = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                guidance_scale=3.5,
                do_sample=True,
            )

        generation_done = True
        gen_time = time.time() - start_gen

        print(f"\nGeneration completed in {gen_time:.1f}s")
        print(f"Tokens per second: {max_new_tokens / gen_time:.1f}")

        # Convert to numpy
        print("\nConverting to audio...")
        audio_data = audio_values[0, 0].cpu().numpy()
        print(f"Audio shape: {audio_data.shape}")
        print(f"Audio duration: {len(audio_data) / sample_rate:.1f}s")

        # Normalize
        audio_data = audio_data / np.abs(audio_data).max()

        # Save using scipy
        print("\nSaving to file...")
        from scipy.io import wavfile

        output_path = Path(__file__).parent / "test_bgm_output.wav"
        audio_int16 = (audio_data * 32767).astype(np.int16)
        wavfile.write(str(output_path), sample_rate, audio_int16)

        print(f"Saved to: {output_path}")
        print(f"File size: {output_path.stat().st_size / 1024:.1f} KB")

        print("\n" + "=" * 60)
        print("TEST PASSED!")
        print("=" * 60)

        return True

    except Exception as e:
        generation_done = True
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        # Cleanup
        del model
        del processor
        if device.type == "mps":
            torch.mps.empty_cache()


if __name__ == "__main__":
    success = test_musicgen()
    sys.exit(0 if success else 1)
