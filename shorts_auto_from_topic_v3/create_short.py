"""One-topic command: local Ollama storyboard -> SDXL images -> Wan -> final MP4.

No upload is performed. The output is a draft awaiting human fact/visual review.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from make_short import make_short
from plan_short import generate_project


ROOT = Path(__file__).resolve().parent


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate an entire draft Short from one topic")
    parser.add_argument("--topic", required=True, help="One science/history/fact topic")
    parser.add_argument("--facts-file", type=Path, help="Optional verified facts to ground narration")
    parser.add_argument("--id", help="Optional unique project ID")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="qwen2.5:7b-instruct")
    parser.add_argument("--comfy-url", default="http://127.0.0.1:8188")
    parser.add_argument("--plan-only", action="store_true", help="Create storyboard without costly rendering")
    args = parser.parse_args()
    notes = args.facts_file.read_text(encoding="utf-8") if args.facts_file else ""
    storyboard = generate_project(args.topic, args.ollama_url, args.model, notes, args.id)
    path = ROOT / ("project_" + storyboard["id"] + ".json")
    if path.exists():
        parser.error(f"Project already exists; refusing to overwrite: {path}")
    path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"New 14-scene storyboard: {path}")
    print("IMPORTANT: factual claims from an offline LLM are unverified. Review before publishing.")
    if args.plan_only:
        print(f"To continue: py make_short.py --project {path.name}")
    else:
        make_short(path, comfy=args.comfy_url)
