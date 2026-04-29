#!/usr/bin/env python3
"""
Orchestrator for the Russian dictionary generation pipeline.

Usage:
    python run_pipeline.py                              # Run all stages
    python run_pipeline.py --stage 0                    # Extract lemmas + filter by frequency
    python run_pipeline.py --stage 1                    # Generate definitions
    python run_pipeline.py --stage 1 --start 502 --count 4000
    python run_pipeline.py --stage 2                    # QA check
    python run_pipeline.py --stage 3                    # Fix failing definitions
"""

import argparse
import subprocess
import sys
import os

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))


def run_script(name: str, extra_args=None):
    cmd = [sys.executable, os.path.join(SCRIPTS_DIR, name)]
    if extra_args:
        cmd.extend(extra_args)

    print(f"\n{'='*60}")
    print(f"Running: {name}")
    print(f"{'='*60}\n")

    result = subprocess.run(cmd, cwd=os.path.dirname(os.path.abspath(__file__)))
    if result.returncode != 0:
        print(f"\nError: {name} failed with exit code {result.returncode}")
        sys.exit(result.returncode)


def main():
    parser = argparse.ArgumentParser(description="Russian Dictionary Pipeline")
    parser.add_argument('--stage', type=int, choices=[0, 1, 2, 3],
                        help="Run specific stage: 0=lemmas, 1=generate, 2=qa, 3=fix")
    parser.add_argument('--start', type=int, default=0,
                        help="Start index for Stage 1 (default: 0)")
    parser.add_argument('--count', type=int, default=None,
                        help="Number of words for Stage 1")
    args = parser.parse_args()

    stage1_args = []
    if args.start > 0:
        stage1_args.extend(['--start', str(args.start)])
    if args.count:
        stage1_args.extend(['--count', str(args.count)])

    if args.stage is not None:
        # Run specific stage
        if args.stage == 0:
            run_script("01_extract_lemmas.py")
            run_script("00_filter_by_frequency.py")
        elif args.stage == 1:
            run_script("02_generate_definitions.py", stage1_args)
        elif args.stage == 2:
            run_script("03_qa_check.py")
        elif args.stage == 3:
            run_script("04_fix_definitions.py")
    else:
        # Run all stages
        run_script("01_extract_lemmas.py")
        run_script("00_filter_by_frequency.py")
        run_script("02_generate_definitions.py", stage1_args)
        run_script("03_qa_check.py")
        run_script("04_fix_definitions.py")

    print(f"\n{'='*60}")
    print("Pipeline complete!")
    print(f"{'='*60}")


if __name__ == '__main__':
    main()
