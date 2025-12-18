#!/usr/bin/env python3
"""Quick MusicGen test with transformers 4.40"""

import os
import time
os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"

import torch
from transformers import AutoProcessor, MusicgenForConditionalGeneration

print(f"Transformers version: {__import__('transformers').__version__}")
print(f"PyTorch version: {torch.__version__}")
print(f"MPS available: {torch.backends.mps.is_available()}")

# Use CPU to avoid MPS issues
device = torch.device("cpu")
print(f"Using device: {device}")

model_name = "facebook/musicgen-medium"
duration = 10  # seconds

print(f"\nLoading {model_name}...")
start = time.time()

processor = AutoProcessor.from_pretrained(model_name)
model = MusicgenForConditionalGeneration.from_pretrained(model_name)
model = model.to(device)
model.eval()

print(f"Loaded in {time.time() - start:.1f}s")

prompt = "Dark, somber orchestral music"
inputs = processor(text=[prompt], padding=True, return_tensors="pt")
inputs = {k: v.to(device) for k, v in inputs.items()}

max_new_tokens = int(duration * 50)
print(f"\nGenerating {duration}s audio ({max_new_tokens} tokens)...")

start = time.time()
with torch.no_grad():
    audio = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=True)

gen_time = time.time() - start
print(f"\nGeneration time: {gen_time:.1f}s")
print(f"Tokens/sec: {max_new_tokens / gen_time:.2f}")
print(f"Real-time factor: {gen_time / duration:.1f}x")
