#!/usr/bin/env python3
"""
Stage 1: Generate definitions for Russian words using Claude API.
Supports resume (skips words already defined) and configurable word range.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

from typing import Optional

import anthropic


def load_existing_definitions(path: str) -> dict:
    """Load previously generated definitions for resume support."""
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_definitions(definitions: dict, path: str):
    """Save definitions to JSON file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(definitions, f, ensure_ascii=False, indent=2)


def call_api_with_retry(client: anthropic.Anthropic, words: list) -> dict:
    """Call Claude API to generate definitions, with retry logic."""
    user_prompt = f"Дай определения для следующих слов: [{', '.join(words)}]"

    for attempt in range(config.MAX_RETRIES):
        try:
            response = client.messages.create(
                model=config.MODEL,
                max_tokens=config.MAX_TOKENS,
                temperature=config.TEMPERATURE,
                system=config.STAGE1_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            text = response.content[0].text.strip()

            # Try to parse JSON — handle potential markdown wrapping
            if text.startswith("```"):
                text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

            return json.loads(text)

        except json.JSONDecodeError as e:
            print(f"  JSON parse error (attempt {attempt + 1}): {e}")
            print(f"  Raw response: {text[:200]}...")
            if attempt < config.MAX_RETRIES - 1:
                time.sleep(config.RETRY_DELAY * (2 ** attempt))
        except anthropic.APIError as e:
            print(f"  API error (attempt {attempt + 1}): {e}")
            if attempt < config.MAX_RETRIES - 1:
                time.sleep(config.RETRY_DELAY * (2 ** attempt))

    print(f"  FAILED after {config.MAX_RETRIES} attempts for batch: {words[:3]}...")
    return {}


def generate_definitions(start: int = 0, count: Optional[int] = None):
    # Load lemmas
    with open(config.LEMMAS_FILE, 'r', encoding='utf-8') as f:
        all_lemmas = [line.strip() for line in f if line.strip()]

    # Apply range
    end = start + count if count else len(all_lemmas)
    lemmas = all_lemmas[start:end]
    print(f"Processing words {start} to {start + len(lemmas)} (of {len(all_lemmas)} total)")

    # Load existing for resume
    definitions = load_existing_definitions(config.DEFINITIONS_FILE)
    already_done = set(definitions.keys())

    # Filter out already-defined words
    to_define = [w for w in lemmas if w not in already_done]
    if len(to_define) < len(lemmas):
        print(f"Resuming: {len(lemmas) - len(to_define)} already defined, {len(to_define)} remaining")

    if not to_define:
        print("All words already defined. Nothing to do.")
        return

    client = anthropic.Anthropic()
    batch_size = config.BATCH_SIZE_GENERATE
    total_batches = (len(to_define) + batch_size - 1) // batch_size

    for i in range(0, len(to_define), batch_size):
        batch = to_define[i:i + batch_size]
        batch_num = i // batch_size + 1
        print(f"Batch {batch_num}/{total_batches}: {batch[:3]}... ({len(batch)} words)")

        result = call_api_with_retry(client, batch)

        if result:
            definitions.update(result)
            save_definitions(definitions, config.DEFINITIONS_FILE)
            print(f"  Got {len(result)} definitions. Total: {len(definitions)}")
        else:
            print(f"  Batch failed, skipping.")

        # Rate limiting
        if i + batch_size < len(to_define):
            time.sleep(1)

    print(f"\nDone. Total definitions: {len(definitions)}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Stage 1: Generate definitions")
    parser.add_argument('--start', type=int, default=0, help="Start index in lemma list")
    parser.add_argument('--count', type=int, default=None, help="Number of words to process")
    args = parser.parse_args()

    generate_definitions(start=args.start, count=args.count)
