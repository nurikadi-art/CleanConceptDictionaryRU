#!/usr/bin/env python3
"""
Stage 0: Extract unique lemmas from the raw word list using pymorphy3.
Filters out proper nouns, abbreviations, and non-Cyrillic entries.
"""

import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

import pymorphy3

CYRILLIC_RE = re.compile(r'^[а-яёА-ЯЁ\-]+$')

# POS tags to keep (dictionary-worthy parts of speech)
KEEP_POS = {
    'NOUN', 'ADJF', 'ADJS', 'COMP', 'VERB', 'INFN', 'PRTF', 'PRTS',
    'GRND', 'ADVB', 'PRED', 'PREP', 'CONJ', 'PRCL', 'INTJ', 'NUMR',
}

# Tags indicating proper nouns — skip these
SKIP_TAGS = {'Name', 'Surn', 'Patr', 'Geox', 'Orgn', 'Trad', 'Abbr'}


def is_valid_word(word: str) -> bool:
    """Check if word is a valid Cyrillic word worth defining."""
    if len(word) < 2:
        return False
    if not CYRILLIC_RE.match(word):
        return False
    return True


def extract_lemmas(input_path: str, output_path: str):
    morph = pymorphy3.MorphAnalyzer()

    print(f"Reading words from {input_path}...")
    with open(input_path, 'r', encoding='utf-8') as f:
        raw_words = [line.strip().lower() for line in f if line.strip()]

    total_forms = len(raw_words)
    print(f"Total word forms: {total_forms:,}")

    print("Extracting lemmas (this may take a while)...")
    lemmas = set()
    skipped_non_cyrillic = 0
    skipped_proper = 0
    skipped_pos = 0

    for i, word in enumerate(raw_words):
        if i % 100_000 == 0 and i > 0:
            print(f"  Processed {i:,}/{total_forms:,} forms, {len(lemmas):,} unique lemmas so far...")

        if not is_valid_word(word):
            skipped_non_cyrillic += 1
            continue

        parsed = morph.parse(word)
        if not parsed:
            continue

        # Take the most likely parse
        best = parsed[0]

        # Skip proper nouns and abbreviations
        if SKIP_TAGS & set(best.tag.grammemes):
            skipped_proper += 1
            continue

        # Check POS
        pos = best.tag.POS
        if pos and pos not in KEEP_POS:
            skipped_pos += 1
            continue

        lemma = best.normal_form
        if is_valid_word(lemma):
            lemmas.add(lemma)

    # Sort alphabetically
    sorted_lemmas = sorted(lemmas)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        for lemma in sorted_lemmas:
            f.write(lemma + '\n')

    print(f"\n--- Results ---")
    print(f"Total word forms:      {total_forms:,}")
    print(f"Skipped (non-Cyrillic): {skipped_non_cyrillic:,}")
    print(f"Skipped (proper nouns): {skipped_proper:,}")
    print(f"Skipped (POS filter):   {skipped_pos:,}")
    print(f"Unique lemmas:         {len(sorted_lemmas):,}")
    print(f"Saved to: {output_path}")


if __name__ == '__main__':
    extract_lemmas(config.RAW_WORDS_FILE, config.LEMMAS_FILE)
