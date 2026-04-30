#!/usr/bin/env python3
"""
Stage 2: QA check on generated definitions using Claude API.
Checks for circular definitions, complexity, template style, emptiness, missing meanings.
"""

import json
import os
import sys
import time

import anthropic

import claude_cli
import config


def call_qa_with_retry(client, batch: dict) -> dict:
    """Call Claude API for QA check, with retry logic."""
    user_prompt = f"Проверь качество следующих определений: {json.dumps(batch, ensure_ascii=False)}"

    for attempt in range(config.MAX_RETRIES):
        text = ""
        try:
            response = client.messages.create(
                model=config.MODEL_QA,
                max_tokens=config.MAX_TOKENS,
                temperature=config.TEMPERATURE,
                system=config.STAGE2_SYSTEM_PROMPT,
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


def qa_check():
    # Load definitions
    if not os.path.exists(config.DEFINITIONS_FILE):
        print(f"Error: {config.DEFINITIONS_FILE} not found. Run Stage 1 first.")
        sys.exit(1)

    with open(config.DEFINITIONS_FILE, 'r', encoding='utf-8') as f:
        definitions = json.load(f)

    print(f"Checking {len(definitions)} definitions...")

    # Load existing QA results for resume
    qa_results = {}
    if os.path.exists(config.QA_RESULTS_FILE):
        with open(config.QA_RESULTS_FILE, 'r', encoding='utf-8') as f:
            qa_results = json.load(f)

    already_checked = set(qa_results.keys())
    to_check = {k: v for k, v in definitions.items() if k not in already_checked}

    if not to_check:
        print("All definitions already checked.")
    else:
        if len(to_check) < len(definitions):
            print(f"Resuming: {len(already_checked)} already checked, {len(to_check)} remaining")

        client = claude_cli.Client()
        words = list(to_check.keys())
        batch_size = config.BATCH_SIZE_QA
        total_batches = (len(words) + batch_size - 1) // batch_size

        for i in range(0, len(words), batch_size):
            batch_words = words[i:i + batch_size]
            batch = {w: definitions[w] for w in batch_words}
            batch_num = i // batch_size + 1

            print(f"Batch {batch_num}/{total_batches}: checking {len(batch)} words...")

            result = call_qa_with_retry(client, batch)

            if result:
                qa_results.update(result)
                os.makedirs(os.path.dirname(config.QA_RESULTS_FILE), exist_ok=True)
                with open(config.QA_RESULTS_FILE, 'w', encoding='utf-8') as f:
                    json.dump(qa_results, f, ensure_ascii=False, indent=2)
                print(f"  Checked {len(result)} words. Total checked: {len(qa_results)}")

            if i + batch_size < len(words):
                time.sleep(1)

    # Print summary
    ok_count = sum(1 for v in qa_results.values() if v.get("status") == "ok")
    fix_count = sum(1 for v in qa_results.values() if v.get("status") == "needs_fix")

    issue_counts = {}
    for v in qa_results.values():
        for issue in v.get("issues", []):
            issue_counts[issue] = issue_counts.get(issue, 0) + 1

    print(f"\n--- QA Results ---")
    print(f"OK:        {ok_count}")
    print(f"Needs fix: {fix_count}")
    if issue_counts:
        print(f"Issues breakdown:")
        for issue, count in sorted(issue_counts.items(), key=lambda x: -x[1]):
            print(f"  {issue}: {count}")


if __name__ == '__main__':
    qa_check()
