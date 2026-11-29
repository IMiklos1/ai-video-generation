"""Generate all scene images (SDXL), animate (Wan 2.2), then assemble a Short.

Requires ComfyUI running locally, the SDXL checkpoint, Wan model, Python 3.12,
and FFmpeg. No n8n, cloud image API, or extra Python packages required.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from assemble_short import assemble
from shorts_worker import make_prompt, output_metadata, request_json, validate_workflow


ROOT = Path(__file__).resolve().parent
IMAGE_WORKFLOW = ROOT / "sdxl_image_workflow_api.json"
VIDEO_WORKFLOW = ROOT / "workflow_api.json"
CHECKPOINT = "sd_xl_base_1.0.safetensors"


def image_seed(project_id: str, scene_id: str) -> int:
    """Stable, distinct seeds for predictable resumable runs."""
    data = (project_id + "/" + scene_id).encode("utf-8")
    return int.from_bytes(hashlib.sha256(data).digest()[:6], "big")


def image_workflow(base: dict, prompt: str, job_id: str, seed: int) -> dict:
    graph = copy.deepcopy(base)
    graph["2"]["inputs"]["text"] = prompt
    graph["5"]["inputs"]["seed"] = seed
    graph["7"]["inputs"]["filename_prefix"] = "shorts/" + job_id
    return graph


def validate_image_workflow(graph: dict) -> None:
    required = {
        "1": "CheckpointLoaderSimple", "2": "CLIPTextEncode",
        "3": "CLIPTextEncode", "4": "EmptyLatentImage",
        "5": "KSampler", "6": "VAEDecode", "7": "SaveImage",
    }
    for node_id, expected in required.items():
        actual = graph.get(node_id, {}).get("class_type")
        if actual != expected:
            raise ValueError(f"Image node {node_id} must be {expected}, got {actual}")


def queue_and_wait(comfy: str, graph: dict, label: str, timeout: int = 2400,
                   poll_seconds: float = 3) -> dict:
    response = request_json(comfy + "/prompt", {"prompt": graph})
    prompt_id = response.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI rejected {label}: {response}")
    print(f"Queued {label} (prompt {prompt_id})", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        history = request_json(comfy + "/history/" + prompt_id).get(prompt_id)
        if history is not None:
            status = history.get("status", {})
            if status.get("status_str") == "error" or status.get("completed") is False:
                raise RuntimeError(f"ComfyUI {label} failed: {str(status)[:1200]}")
            return history
        time.sleep(poll_seconds)
    raise TimeoutError(f"{label} timed out; inspect the ComfyUI queue before retrying")


def image_metadata(history: dict) -> dict:
    images = history.get("outputs", {}).get("7", {}).get("images", [])
    if not images or not isinstance(images[0], dict) or "filename" not in images[0]:
        raise RuntimeError("ComfyUI saved no image metadata in the expected node 7")
    return images[0]


def download_result(comfy: str, meta: dict, target: Path) -> None:
    params = urlencode({"filename": meta["filename"],
                        "subfolder": meta.get("subfolder", ""),
                        "type": meta.get("type", "output")})
    temp = target.with_name(target.name + ".partial")
    try:
        with (urlopen(comfy + "/view?" + params, timeout=180) as response,
              temp.open("wb") as output):
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        if temp.stat().st_size < 1000:
            raise RuntimeError(f"Downloaded output is unexpectedly small: {target.name}")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def upload_start_image(comfy: str, image_path: Path, requested_name: str) -> str:
    """Send the local SDXL PNG to ComfyUI/input for Wan's LoadImage node."""
    boundary = "----ShortsBoundary" + secrets.token_hex(12)
    image = image_path.read_bytes()
    header = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{requested_name}"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode("ascii")
    body = header + image + f"\r\n--{boundary}--\r\n".encode("ascii")
    request = Request(comfy + "/upload/image", data=body,
                      headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                      method="POST")
    with urlopen(request, timeout=180) as response:
        uploaded = json.load(response)
    name = uploaded.get("name")
    if not isinstance(name, str) or not name:
        raise RuntimeError(f"ComfyUI did not return an uploaded image name: {uploaded}")
    return name


def check_checkpoint(comfy: str) -> None:
    models = request_json(comfy + "/models/checkpoints")
    if not isinstance(models, list) or CHECKPOINT not in models:
        raise RuntimeError(
            f"SDXL checkpoint {CHECKPOINT} is missing from ComfyUI/models/checkpoints. "
            "Install it once, then restart/refresh ComfyUI before running this script."
        )


def save_generated_manifest(target: Path, project: dict) -> None:
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, target)


def make_short(project_path: Path, comfy: str = "http://127.0.0.1:8188",
               scene_id: str | None = None, images_only: bool = False,
               videos_only: bool = False, skip_assemble: bool = False) -> None:
    comfy = comfy.rstrip("/")
    project_path = project_path.resolve()
    original = json.loads(project_path.read_text(encoding="utf-8"))
    if (not isinstance(original.get("id"), str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", original["id"])
            or not original.get("scenes")):
        raise ValueError("Project needs a safe ID (letters/numbers/_/-) and at least one scene")
    root = project_path.parent / "projects" / original["id"]
    root.mkdir(parents=True, exist_ok=True)
    generated_path = root / "project_generated.json"
    if generated_path.exists():
        generated = json.loads(generated_path.read_text(encoding="utf-8"))
    else:
        generated = copy.deepcopy(original)
    by_id = {scene["id"]: scene for scene in generated["scenes"]}
    selected = [scene for scene in original["scenes"]
                if scene_id is None or scene["id"] == scene_id]
    if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", scene["id"])
           for scene in selected):
        raise ValueError("Scene IDs must be short and contain only letters, numbers, _ or -")
    if not selected:
        raise ValueError(f"Scene {scene_id!r} not found")
    stills = root / "stills"
    clips = root / "clips"
    stills.mkdir(exist_ok=True)
    clips.mkdir(exist_ok=True)
    image_base = json.loads(IMAGE_WORKFLOW.read_text(encoding="utf-8"))
    video_base = json.loads(VIDEO_WORKFLOW.read_text(encoding="utf-8"))
    validate_image_workflow(image_base)
    validate_workflow(video_base)
    request_json(comfy + "/system_stats")

    if not videos_only:
        check_checkpoint(comfy)
        # Image-first batching avoids swapping between SDXL and Wan for every shot.
        for scene in selected:
            sid = scene["id"]
            target = stills / (sid + ".png")
            if not target.exists():
                if not scene.get("image_prompt"):
                    raise ValueError(f"No image_prompt for scene {sid}")
                graph = image_workflow(image_base, scene["image_prompt"],
                                       f"{original['id']}_{sid}", image_seed(original["id"], sid))
                history = queue_and_wait(comfy, graph, f"image {sid}", timeout=1200)
                download_result(comfy, image_metadata(history), target)
                print(f"Saved SDXL still: {target}", flush=True)
            else:
                print(f"Reusing existing SDXL still: {target}", flush=True)
            if not by_id[sid].get("generated_input_name"):
                name = upload_start_image(comfy, target, f"{original['id']}_{sid}.png")
                by_id[sid]["generated_input_name"] = name
                by_id[sid]["image_filename"] = name
                save_generated_manifest(generated_path, generated)
                print(f"Uploaded starting image to ComfyUI: {name}", flush=True)
    if images_only:
        print(f"All selected starting images are generated. Manifest: {generated_path}")
        return

    for scene in selected:
        sid = scene["id"]
        target = clips / (sid + ".mp4")
        if target.exists():
            print(f"Reusing existing Wan clip: {target}", flush=True)
            continue
        input_name = by_id[sid].get("generated_input_name")
        if not input_name:
            raise ValueError(
                f"Scene {sid} has no generated image uploaded to ComfyUI. "
                "Run without --videos-only first."
            )
        graph = make_prompt(video_base, {
            "job_id": f"{original['id']}_{sid}",
            "prompt": scene["motion_prompt"],
            "image_filename": input_name,
        })
        history = queue_and_wait(comfy, graph, f"Wan video {sid}", timeout=2400)
        download_result(comfy, output_metadata(history), target)
        print(f"Saved Wan clip: {target}", flush=True)

    if scene_id or skip_assemble:
        print("Scene test complete. Full final edit is skipped for a partial scene run.")
        return
    result = assemble(generated_path)
    print("FULL SHORT READY FOR HUMAN REVIEW:", result)
    print("No upload has occurred.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Full local SDXL -> Wan 2.2 -> narration -> Short")
    parser.add_argument("--project", default=str(ROOT / "project_saturn.json"))
    parser.add_argument("--comfy-url", default="http://127.0.0.1:8188")
    parser.add_argument("--scene", help="Test only one scene (for example 01)")
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument("--images-only", action="store_true", help="Generate and upload all starting images, no videos")
    choices.add_argument("--videos-only", action="store_true", help="Animate previously generated images only")
    parser.add_argument("--skip-assemble", action="store_true")
    args = parser.parse_args()
    make_short(Path(args.project), args.comfy_url, args.scene,
               args.images_only, args.videos_only, args.skip_assemble)
