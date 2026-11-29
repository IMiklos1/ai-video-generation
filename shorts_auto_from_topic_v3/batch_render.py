"""Render Wan 2.2 scenes one-by-one through the existing localhost worker.

Run this only after putting the per-scene start images in ComfyUI/input.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent


def worker_json(url: str, body: dict | None = None) -> dict:
    key = os.environ.get("SHORTS_API_KEY", "")
    headers = {"X-API-Key": key} if key else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, headers=headers,
                      data=json.dumps(body).encode("utf-8") if body is not None else None,
                      method="POST" if body is not None else "GET")
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Worker returned {exc.code}: {exc.read(1000)!r}") from exc


def run(project_path: Path, selected: str | None, render_all: bool,
        revision: str, worker_url: str) -> None:
    project_path = project_path.resolve()
    project = json.loads(project_path.read_text(encoding="utf-8"))
    output_dir = project_path.parent / "clips"
    output_dir.mkdir(parents=True, exist_ok=True)
    if render_all:
        scenes = project["scenes"]
    else:
        scenes = [scene for scene in project["scenes"] if scene["id"] == selected]
        if not scenes:
            raise ValueError(f"Scene {selected!r} was not found in project")
    for scene in scenes:
        target = output_dir / (scene["id"] + ".mp4")
        if target.exists():
            print(f"Already exists, skipping without overwrite: {target}")
            continue
        job_id = f"{project['id']}-{scene['id']}-{revision}"
        print(f"Submitting {job_id} with reference image {scene['image_filename']}")
        job = worker_json(worker_url + "/jobs", {
            "job_id": job_id,
            "image_filename": scene["image_filename"],
            "prompt": scene["motion_prompt"],
        })
        print("Worker status:", job.get("status"))
        while job["status"] not in ("completed", "failed"):
            time.sleep(5)
            job = worker_json(worker_url + "/jobs/" + job_id)
        if job["status"] != "completed":
            raise RuntimeError(f"{job_id} failed: {job.get('error', 'unknown error')}")
        source = Path(job["video_path"])
        if not source.is_file():
            raise FileNotFoundError(f"Worker output is missing: {source}")
        shutil.copy2(source, target)
        print("Saved scene:", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate scene clips one at a time")
    parser.add_argument("--project", default=str(ROOT / "project_saturn.json"))
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--scene", default="01", help="Scene ID, e.g. 01 (default)")
    choice.add_argument("--all", action="store_true", help="Render all missing scenes (could take ~30 min)")
    parser.add_argument("--revision", default="v1", help="Change for a fresh re-render ID")
    parser.add_argument("--worker-url", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    run(Path(args.project), args.scene, args.all, args.revision, args.worker_url.rstrip("/"))
