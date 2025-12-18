#!/usr/bin/env python3
"""
Optimized MusicGen test - trying different configurations to find fastest approach.
"""

import sys
import os
import time
from pathlib import Path

# Disable MPS fallback warnings
os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"

import torch
import numpy as np


def test_configuration(device_str: str, dtype: torch.dtype, use_compile: bool = False):
    """Test MusicGen with specific configuration."""

    print(f"\n{'='*60}")
    print(f"Testing: device={device_str}, dtype={dtype}, compile={use_compile}")
    print(f"{'='*60}")

    from transformers import AutoProcessor, MusicgenForConditionalGeneration

    model_name = "facebook/musicgen-small"
    duration = 10  # seconds
    prompt = "Somber, orchestral strings, emotional, cinematic"

    # Load model
    print("Loading model...")
    start_load = time.time()

    processor = AutoProcessor.from_pretrained(model_name)
    model = MusicgenForConditionalGeneration.from_pretrained(
        model_name,
        torch_dtype=dtype,
    )

    if device_str == "mps":
        device = torch.device("mps")
    else:
        device = torch.device("cpu")

    model = model.to(device)
    model.eval()

    # Optional: torch.compile for potential speedup (PyTorch 2.0+)
    if use_compile and hasattr(torch, 'compile'):
        print("Applying torch.compile()...")
        try:
            model = torch.compile(model, mode="reduce-overhead")
        except Exception as e:
            print(f"torch.compile failed: {e}")

    load_time = time.time() - start_load
    print(f"Model loaded in {load_time:.1f}s")

    # Prepare inputs
    inputs = processor(
        text=[prompt],
        padding=True,
        return_tensors="pt",
    )
    inputs = {k: v.to(device) for k, v in inputs.items()}

    # Calculate tokens
    sample_rate = model.config.audio_encoder.sampling_rate
    max_new_tokens = int(duration * 50)  # ~50 tokens per second

    print(f"Generating {duration}s audio ({max_new_tokens} tokens)...")

    # Generate with timing
    start_gen = time.time()

    try:
        with torch.no_grad():
            # Try with torch.inference_mode for potential speedup
            with torch.inference_mode():
                audio_values = model.generate(
                    **inputs,
                    max_new_tokens=max_new_tokens,
                    guidance_scale=3.0,
                    do_sample=True,
                )

        gen_time = time.time() - start_gen
        tokens_per_sec = max_new_tokens / gen_time

        print(f"Generation completed in {gen_time:.1f}s")
        print(f"Tokens per second: {tokens_per_sec:.2f}")
        print(f"Real-time factor: {gen_time / duration:.1f}x (lower is better)")

        return {
            "device": device_str,
            "dtype": str(dtype),
            "compile": use_compile,
            "gen_time": gen_time,
            "tokens_per_sec": tokens_per_sec,
            "success": True,
        }

    except Exception as e:
        print(f"Generation failed: {e}")
        return {
            "device": device_str,
            "dtype": str(dtype),
            "compile": use_compile,
            "error": str(e),
            "success": False,
        }

    finally:
        # Cleanup
        del model
        del processor
        if device_str == "mps":
            torch.mps.empty_cache()


def main():
    print("MusicGen Performance Test")
    print(f"PyTorch version: {torch.__version__}")
    print(f"MPS available: {torch.backends.mps.is_available()}")

    results = []

    # Test configurations - order from most likely to work well to least
    configs = [
        # CPU with float32 (baseline)
        ("cpu", torch.float32, False),
        # MPS with float32
        ("mps", torch.float32, False),
        # CPU with compile
        ("cpu", torch.float32, True),
    ]

    for device, dtype, compile_flag in configs:
        if device == "mps" and not torch.backends.mps.is_available():
            print(f"\nSkipping MPS test - not available")
            continue

        result = test_configuration(device, dtype, compile_flag)
        results.append(result)

        # Clear memory between tests
        import gc
        gc.collect()
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()

    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)

    successful = [r for r in results if r["success"]]
    if successful:
        best = min(successful, key=lambda x: x["gen_time"])
        print(f"\nFastest configuration:")
        print(f"  Device: {best['device']}")
        print(f"  Dtype: {best['dtype']}")
        print(f"  Compile: {best['compile']}")
        print(f"  Time: {best['gen_time']:.1f}s for 10s audio")
        print(f"  Speed: {best['tokens_per_sec']:.2f} tokens/sec")

    print("\nAll results:")
    for r in results:
        if r["success"]:
            print(f"  {r['device']}/{r['dtype']}: {r['gen_time']:.1f}s ({r['tokens_per_sec']:.2f} tok/s)")
        else:
            print(f"  {r['device']}/{r['dtype']}: FAILED - {r.get('error', 'unknown')}")


if __name__ == "__main__":
    main()
