"""Optional offline topic -> script + 14-scene storyboard using local Ollama.

No paid LLM API. The resulting claims must still be fact-checked by a human.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
MODEL_DEFAULT = "qwen2.5:7b-instruct"


def topic_slug(topic: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_")[:32].strip("_")
    return value or "short"


def storyboard_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "narration": {"type": "string"},
            "scenes": {
                "type": "array", "minItems": 14, "maxItems": 14,
                "items": {
                    "type": "object",
                    "properties": {
                        "image_prompt": {"type": "string"},
                        "motion_prompt": {"type": "string"},
                    },
                    "required": ["image_prompt", "motion_prompt"],
                },
            },
        },
        "required": ["title", "narration", "scenes"],
    }


def validate_storyboard(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("LLM did not return an object")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError("Missing title")
    if not isinstance(data.get("narration"), str) or not data["narration"].strip():
        raise ValueError("Missing narration")
    if not isinstance(data.get("scenes"), list) or len(data["scenes"]) != 14:
        raise ValueError("Expected exactly 14 scene prompts")
    for scene in data["scenes"]:
        if not isinstance(scene, dict):
            raise ValueError("Scene must be a JSON object")
        for key in ("image_prompt", "motion_prompt"):
            if not isinstance(scene.get(key), str) or not scene[key].strip():
                raise ValueError(f"Scene is missing {key}")


def generate_project(topic: str, ollama_url: str, model: str,
                     facts: str = "", project_id: str | None = None) -> dict:
    if not topic.strip():
        raise ValueError("Topic must not be empty")
    system = (
        "You write accurate, compelling short documentary scripts for science, "
        "history and interesting facts. Output only valid JSON conforming to the schema. "
        "Plan EXACTLY 14 visually distinct 2-second scenes for one 20-30s YouTube Short. "
        "Create a 55-70 word English narration with a strong opening hook, "
        "one surprising reveal, a complete ending, and no sponsor callout. "
        "Keep statements modest and factual; never invent specific numbers, quotes, "
        "dates or scientific conclusions. If facts were provided, use only those facts. "
        "Write detailed IMAGE prompts for 9:16 vertical realistic documentary stills, "
        "no words/text/labels, with DIFFERENT compositions for each scene. "
        "Write simple, smooth MOTION prompts for image-to-video, avoiding morphing. "
        "Scenes must match the narration's story arc."
    )
    prompt = f"Topic: {topic.strip()}\n"
    if facts.strip():
        prompt += "Verified fact notes supplied by user:\n" + facts.strip() + "\n"
    else:
        prompt += "No verified source notes supplied. Do not claim your facts have been verified.\n"
    prompt += "Return JSON with title, narration, scenes[14] (each image_prompt, motion_prompt)."
    body = {
        "model": model,
        "system": system,
        "prompt": prompt,
        "format": storyboard_schema(),
        "options": {"temperature": 0.2},
        "stream": False,
        "keep_alive": 0,
    }
    request = Request(
        ollama_url.rstrip("/") + "/api/generate",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urlopen(request, timeout=600) as response:
            ollama = json.load(response)
    except URLError as exc:
        raise RuntimeError(
            f"Could not reach Ollama at {ollama_url}. Install Ollama and run "
            f"'ollama pull {model}' first: {exc}"
        ) from exc
    output = json.loads(ollama["response"])
    validate_storyboard(output)
    pid = project_id or (topic_slug(topic) + "_" + time.strftime("%Y%m%d_%H%M%S"))
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", pid):
        raise ValueError("Project ID must be <=64 letters/numbers/underscore/hyphen")
    scenes = []
    for i, scene in enumerate(output["scenes"], 1):
        sid = f"{i:02d}"
        scenes.append({
            "id": sid,
            "image_filename": f"{pid}_{sid}.png",
            "image_prompt": scene["image_prompt"].strip(),
            "motion_prompt": scene["motion_prompt"].strip(),
        })
    return {
        "id": pid,
        "topic": topic,
        "title": output["title"].strip(),
        "narration": output["narration"].strip(),
        "tts_rate": 1,
        "fact_check_status": "UNVERIFIED - review before publishing",
        "source_notes": facts,
        "scenes": scenes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate a storyboard from ONE topic via local Ollama")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--facts-file", type=Path, help="Optional fact-checked notes to ground the script")
    parser.add_argument("--model", default=MODEL_DEFAULT)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--id", help="Optional unique project ID")
    args = parser.parse_args()
    notes = args.facts_file.read_text(encoding="utf-8") if args.facts_file else ""
    project = generate_project(args.topic, args.ollama_url, args.model, notes, args.id)
    out = ROOT / ("project_" + project["id"] + ".json")
    if out.exists():
        parser.error(f"Already exists; will not overwrite: {out}")
    out.write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Created storyboard:", out)
    print("Narration words:", len(project["narration"].split()))
    print("Fact check status: UNVERIFIED. Please check the claims before publishing.")
    print(f"Next: py make_short.py --project {out.name}")
