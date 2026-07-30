#!/usr/bin/env python3
"""Batch search for arxiv IDs for papers missing them."""
import json, os, re, sys
from urllib.request import urlopen, quote

papers = [
    "DeepSeek-V2", "DeepSeek-V3", "DeepSeek-R1",
    "DistServe", "Mooncake", "Splitwise",
    "FlashAttention", "FlashAttention-v2", "FlashInfer",
    "Medusa speculative decoding", "Eagle speculative decoding",
    "Megatron-LM", "ZeRO DeepSpeed", "ZeroBubble pipeline",
    "GRPO reinforcement learning", "SLO Goodput LLM serving",
    "ContextParallelism Long Context"
]

results = {}
for p in papers:
    try:
        url = f"https://arxiv.org/search/?query={quote(p)}&searchtype=all"
        data = urlopen(url, timeout=10).read().decode('utf-8', errors='replace')
        # Find first arxiv ID
        ids = re.findall(r'arXiv:(\d{4}\.\d{5})', data)
        if ids:
            results[p] = ids[0]
        else:
            results[p] = None
    except Exception as e:
        results[p] = f"ERROR: {e}"

for k, v in results.items():
    print(f"  {v}  {k}")
