#!/usr/bin/env python3
"""
Stage 0b: Filter lemmas by frequency.
Cross-references lemmas with a frequency list and keeps the top N most common words.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

CYRILLIC_RE = re.compile(r'^[а-яёА-ЯЁ\-]+$')


def load_frequency(path):
    """Load frequency data: word -> count."""
    freq = {}
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            parts = line.strip().split(' ', 1)
            if len(parts) == 2:
                word, count = parts[0].lower(), int(parts[1])
                freq[word] = count
    return freq


def load_lemmas(path):
    """Load lemma list."""
    with open(path, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f if line.strip()]


def filter_lemmas(target_count=50000):
    freq_path = os.path.join(config.DATA_DIR, "ru_frequency.txt")
    lemmas_path = config.LEMMAS_FILE
    output_path = os.path.join(config.OUTPUT_DIR, "lemmas_filtered.txt")

    print(f"Loading frequency data from {freq_path}...")
    freq = load_frequency(freq_path)
    print(f"  Frequency entries: {len(freq):,}")

    print(f"Loading lemmas from {lemmas_path}...")
    lemmas = load_lemmas(lemmas_path)
    print(f"  Lemmas: {len(lemmas):,}")

    # Score each lemma by frequency
    # For lemmas not in the frequency list, try pymorphy3 to find alternate forms
    scored = []
    matched = 0
    unmatched = 0

    for lemma in lemmas:
        if lemma in freq:
            scored.append((lemma, freq[lemma]))
            matched += 1
        else:
            # Try without ё -> е replacement (common in frequency lists)
            lemma_no_yo = lemma.replace('ё', 'е')
            if lemma_no_yo in freq:
                scored.append((lemma, freq[lemma_no_yo]))
                matched += 1
            else:
                unmatched += 1

    print(f"  Matched with frequency data: {matched:,}")
    print(f"  No frequency data: {unmatched:,}")

    # Sort by frequency (highest first)
    scored.sort(key=lambda x: -x[1])

    # Take top N
    top = scored[:target_count]

    # Sort alphabetically for the output file
    top_alpha = sorted(top, key=lambda x: x[0])

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        for word, count in top_alpha:
            f.write(f"{word}\n")

    # Also save with frequency scores for reference
    freq_output = os.path.join(config.OUTPUT_DIR, "lemmas_filtered_with_freq.txt")
    with open(freq_output, 'w', encoding='utf-8') as f:
        for word, count in scored[:target_count]:
            f.write(f"{word}\t{count}\n")

    print(f"\n--- Results ---")
    print(f"Total lemmas: {len(lemmas):,}")
    print(f"With frequency data: {matched:,}")
    print(f"Selected top {target_count:,} (actual: {len(top):,})")
    if top:
        print(f"Frequency range: {top[0][1]:,} ('{top[0][0]}') to {top[-1][1]:,} ('{top[-1][0]}')")
    print(f"Saved to: {output_path}")
    print(f"Frequency-ranked list: {freq_output}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Filter lemmas by frequency")
    parser.add_argument('--count', type=int, default=50000, help="Number of top words to keep (default: 50000)")
    args = parser.parse_args()

    filter_lemmas(target_count=args.count)
