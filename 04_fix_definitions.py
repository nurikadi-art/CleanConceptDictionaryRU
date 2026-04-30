#!/usr/bin/env python3
"""
Stage 3: Fix definitions that failed QA check using Claude API.
Merges fixes back into the main definitions file.
"""

import json
import os
import sys
import time

import anthropic

import claude_cli
import config


def call_fix_with_retry(client, batch: dict) -> dict:
    """Call Claude API to fix definitions, with retry logic."""
    user_prompt = (
        "Исправь следующие определения. Проблемы указаны в скобках: "
        + json.dumps(batch, ensure_ascii=False)
    )

    for attempt in range(config.MAX_RETRIES):
        text = ""
        try:
            response = client.messages.create(
                model=config.MODEL_FIX,
                max_tokens=config.MAX_TOKENS,
                temperature=config.TEMPERATURE,
                system=config.STAGE3_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            text = response.content[0].text.strip()

            if text.startswith("```"):
                text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

            return json.loads(text)

        except json.JSONDecodeError as e:
            print(f"  JSON parse error (attempt {attempt + 1}): {e}")
            print(f"  Raw response: {text[:200]}...")
            if attempt < config.MAX_RETRIES - 1:
                time.sleep(config.RETRY_DELAY * (2 ** attempt))
        except (anthropic.APIError, RuntimeError) as e:
            print(f"  API error (attempt {attempt + 1}): {e}")
            if attempt < config.MAX_RETRIES - 1:
                time.sleep(config.RETRY_DELAY * (2 ** attempt))

    print(f"  FAILED after {config.MAX_RETRIES} attempts")
    return {}


def fix_definitions():
    # Load QA results
    if not os.path.exists(config.QA_RESULTS_FILE):
        print(f"Error: {config.QA_RESULTS_FILE} not found. Run Stage 2 first.")
        sys.exit(1)

    with open(config.QA_RESULTS_FILE, 'r', encoding='utf-8') as f:
        qa_results = json.load(f)

    # Load original definitions
    with open(config.DEFINITIONS_FILE, 'r', encoding='utf-8') as f:
        definitions = json.load(f)

    # Filter for needs_fix entries
    to_fix = {}
    for word, result in qa_results.items():
        if result.get("status") == "needs_fix":
            to_fix[word] = {
                "definition": result.get("current", definitions.get(word, "")),
                "issues": result.get("issues", []),
            }

    print(f"Definitions needing fixes: {len(to_fix)}")

    if not to_fix:
        print("Nothing to fix! Copying definitions as final.")
        os.makedirs(os.path.dirname(config.FINAL_DEFINITIONS_FILE), exist_ok=True)
        with open(config.FINAL_DEFINITIONS_FILE, 'w', encoding='utf-8') as f:
            json.dump(definitions, f, ensure_ascii=False, indent=2)
        return

    # Check for already-fixed words (from QA pass that provided fixes directly)
    already_fixed = {}
    still_need_fix = {}
    for word, data in to_fix.items():
        qa_entry = qa_results[word]
        if qa_entry.get("fixed"):
            already_fixed[word] = qa_entry["fixed"]
        else:
            still_need_fix[word] = data

    if already_fixed:
        print(f"  {len(already_fixed)} already have fixes from QA pass")
        definitions.update(already_fixed)

    if still_need_fix:
        print(f"  {len(still_need_fix)} need API calls to fix")

        client = claude_cli.Client()
        words = list(still_need_fix.keys())
        batch_size = config.BATCH_SIZE_FIX
        total_batches = (len(words) + batch_size - 1) // batch_size

        for i in range(0, len(words), batch_size):
            batch_words = words[i:i + batch_size]
            batch = {w: still_need_fix[w] for w in batch_words}
            batch_num = i // batch_size + 1

            print(f"Batch {batch_num}/{total_batches}: fixing {len(batch)} words...")

            result = call_fix_with_retry(client, batch)

            if result:
                definitions.update(result)
                print(f"  Fixed {len(result)} definitions.")

            if i + batch_size < len(words):
                time.sleep(1)

    # Save final merged definitions
    os.makedirs(os.path.dirname(config.FINAL_DEFINITIONS_FILE), exist_ok=True)
    with open(config.FINAL_DEFINITIONS_FILE, 'w', encoding='utf-8') as f:
        json.dump(definitions, f, ensure_ascii=False, indent=2)

    print(f"\nDone. Final definitions saved to {config.FINAL_DEFINITIONS_FILE}")
    print(f"Total definitions: {len(definitions)}")


if __name__ == '__main__':
    fix_definitions()
