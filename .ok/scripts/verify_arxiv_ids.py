#!/usr/bin/env python3
"""Verify known arxiv IDs for paper notes."""
import urllib.request, re, time

papers = {
    "2405.04434": "DeepSeek-V2",
    "2412.19437": "DeepSeek-V3",
    "2501.12948": "DeepSeek-R1",
    "2401.09670": "DistServe",
    "2407.00012": "Mooncake",  # or whatever
    "2311.18677": "Splitwise",
    "2205.14135": "FlashAttention",
    "2307.08691": "FlashAttention-v2",
    "2401.10774": "Medusa",
    "2401.15077": "Eagle",
    "1909.08053": "Megatron-LM",
    "1910.02054": "ZeRO-DeepSpeed",
    "2401.10241": "ZeroBubble",
    "2402.03300": "GRPO",
}

for aid, name in papers.items():
    try:
        url = f"https://arxiv.org/abs/{aid}"
        data = urllib.request.urlopen(url, timeout=10).read().decode('utf-8', errors='replace')
        # Extract title
        title_match = re.search(r'<title>(.*?)</title>', data, re.DOTALL)
        if title_match:
            title = title_match.group(1).replace('\n', ' ').strip()[:100]
        else:
            title = "NO TITLE"
        print(f"✓ {aid}  {name:<25s}  -> {title}")
    except Exception as e:
        print(f"✗ {aid}  {name:<25s}  -> ERROR: {e}")
    time.sleep(1)
