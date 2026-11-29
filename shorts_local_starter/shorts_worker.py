"""Small dependency-free Windows worker for the user's Wan 2.2 ComfyUI workflow.

Designed to be called from n8n (HTTP) or tested manually via PowerShell.
One GPU job runs at a time. Requires Python 3.12+, no pip packages.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import hmac
import json
import os
from pathlib import Path
import queue
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
NODE_IDS = {"sampler": "3", "positive": "6", "negative": "7",
            "latent": "55", "image": "56", "save": "58"}
NODE_CLASSES = {"sampler": "KSampler", "positive": "CLIPTextEncode",
                "negative": "CLIPTextEncode", "latent": "Wan22ImageToVideoLatent",
                "image": "LoadImage", "save": "SaveVideo"}


def json_bytes(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def validate_workflow(workflow: dict) -> None:
    for key, node_id in NODE_IDS.items():
        actual = workflow.get(node_id, {}).get("class_type")
        if actual != NODE_CLASSES[key]:
            raise ValueError(f"Workflow node {node_id} must be {NODE_CLASSES[key]}, got {actual}")


def validate_job(body: object) -> dict:
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object")
    job_id = body.get("job_id")
    if not isinstance(job_id, str) or not JOB_ID_RE.fullmatch(job_id):
        raise ValueError("job_id must be 1-64 characters: letters, digits, underscores or hyphens")
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
        raise ValueError("prompt is required and must be at most 4000 characters")
    image = body.get("image_filename")
    if (not isinstance(image, str) or not image or len(image) > 200
            or "/" in image or "\\" in image or image in (".", "..")
            or Path(image).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")):
        raise ValueError("image_filename must be a PNG/JPEG/WebP basename already in ComfyUI/input")
    cleaned = {"job_id": job_id, "prompt": prompt.strip(), "image_filename": image}
    if "negative_prompt" in body and body["negative_prompt"] is not None:
        neg = body["negative_prompt"]
        if not isinstance(neg, str) or len(neg) > 4000:
            raise ValueError("negative_prompt must be a string up to 4000 characters")
        cleaned["negative_prompt"] = neg
    if "seed" in body and body["seed"] is not None:
        seed = body["seed"]
        if type(seed) is not int or not 0 <= seed < 2**53:
            raise ValueError("seed must be a nonnegative integer below 2^53")
        cleaned["seed"] = seed
    return cleaned


def make_prompt(base: dict, job: dict) -> dict:
    workflow = copy.deepcopy(base)
    workflow[NODE_IDS["positive"]]["inputs"]["text"] = job["prompt"]
    workflow[NODE_IDS["image"]]["inputs"]["image"] = job["image_filename"]
    if "negative_prompt" in job:
        workflow[NODE_IDS["negative"]]["inputs"]["text"] = job["negative_prompt"]
    workflow[NODE_IDS["sampler"]]["inputs"]["seed"] = job.get("seed", secrets.randbits(53))
    workflow[NODE_IDS["save"]]["inputs"]["filename_prefix"] = "video/Shorts_" + job["job_id"]
    return workflow


def request_json(url: str, data: dict | None = None, timeout: int = 30) -> dict:
    request = Request(url, data=json_bytes(data) if data is not None else None,
                      headers={"Content-Type": "application/json"} if data is not None else {},
                      method="POST" if data is not None else "GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        body = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"ComfyUI HTTP {exc.code}: {body}") from exc
    except URLError as exc:
        raise RuntimeError(f"Cannot reach ComfyUI at {url}: {exc.reason}") from exc


def output_metadata(history_record: dict) -> dict:
    """Find SaveVideo's file metadata without assuming an output-array name."""
    outputs = history_record.get("outputs", {})
    for node_id in (NODE_IDS["save"], *outputs):
        if node_id not in outputs:
            continue
        for value in outputs[node_id].values():
            if isinstance(value, list):
                for item in value:
                    if (isinstance(item, dict) and isinstance(item.get("filename"), str)
                            and item["filename"].lower().endswith(".mp4")):
                        return item
    raise RuntimeError("ComfyUI finished, but no MP4 metadata was found in /history")


class Worker:
    def __init__(self, root: Path, workflow: dict, comfy_url: str,
                 poll_seconds: float = 3, timeout_seconds: int = 2400):
        self.root = root
        self.workflow = workflow
        self.comfy_url = comfy_url.rstrip("/")
        self.poll_seconds = poll_seconds
        self.timeout_seconds = timeout_seconds
        self.jobs_dir = root / "jobs"
        self.videos_dir = root / "videos"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.pending: queue.Queue[str] = queue.Queue()
        # No automatic re-queue on a restart: an existing GPU job may still run.
        for path in self.jobs_dir.glob("*.json"):
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
                if state.get("status") in ("queued", "running"):
                    state.update(status="failed", error="Worker restarted; inspect ComfyUI history before retrying")
                    self._write(state)
            except (OSError, ValueError, KeyError):
                continue
        threading.Thread(target=self._loop, daemon=True, name="one-gpu-queue").start()

    def _path(self, job_id: str) -> Path:
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("Invalid job ID")
        return self.jobs_dir / (job_id + ".json")

    def _write(self, record: dict) -> None:
        path = self._path(record["job_id"])
        temp_path = path.with_suffix(".tmp")
        temp_path.write_bytes(json_bytes(record))
        os.replace(temp_path, path)

    def get(self, job_id: str) -> dict | None:
        with self.lock:
            path = self._path(job_id)
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def submit(self, body: object) -> tuple[dict, bool]:
        job = validate_job(body)
        digest = hashlib.sha256(json_bytes(job)).hexdigest()
        with self.lock:
            path = self._path(job["job_id"])
            if path.exists():
                old = json.loads(path.read_text(encoding="utf-8"))
                if old.get("request_hash") != digest:
                    raise ValueError("job_id already exists with different inputs; choose a new ID")
                return old, False
            record = {**job, "status": "queued", "request_hash": digest,
                      "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            self._write(record)
            self.pending.put(job["job_id"])
        return record, True

    def _update(self, job_id: str, **changes: object) -> dict:
        with self.lock:
            path = self._path(job_id)
            state = json.loads(path.read_text(encoding="utf-8"))
            state.update(changes)
            self._write(state)
            return state

    def _loop(self) -> None:
        while True:
            job_id = self.pending.get()
            try:
                self._run(job_id)
            except Exception as exc:
                self._update(job_id, status="failed", error=str(exc)[:2000])
            finally:
                self.pending.task_done()

    def _run(self, job_id: str) -> None:
        job = self.get(job_id)
        assert job is not None
        self._update(job_id, status="running", started_at=time.time())
        workflow = make_prompt(self.workflow, job)
        reply = request_json(self.comfy_url + "/prompt", {"prompt": workflow})
        prompt_id = reply.get("prompt_id")
        if not prompt_id:
            raise RuntimeError("ComfyUI did not return prompt_id: " + str(reply)[:800])
        self._update(job_id, comfy_prompt_id=prompt_id)
        deadline = time.monotonic() + self.timeout_seconds
        history_record = None
        while time.monotonic() < deadline:
            history = request_json(self.comfy_url + "/history/" + prompt_id)
            history_record = history.get(prompt_id)
            if history_record is not None:
                status = history_record.get("status", {})
                if status.get("status_str") == "error" or status.get("completed") is False:
                    raise RuntimeError("ComfyUI execution failed: " + str(status)[:1000])
                break
            time.sleep(self.poll_seconds)
        if history_record is None:
            raise TimeoutError("ComfyUI job exceeded timeout; inspect ComfyUI queue before retrying")
        video = output_metadata(history_record)
        params = urlencode({"filename": video["filename"],
                            "subfolder": video.get("subfolder", ""),
                            "type": video.get("type", "output")})
        target = self.videos_dir / (job_id + ".mp4")
        partial = target.with_suffix(".mp4.part")
        try:
            with (urlopen(self.comfy_url + "/view?" + params, timeout=180) as response,
                  partial.open("wb") as file):
                while chunk := response.read(1024 * 1024):
                    file.write(chunk)
            if partial.stat().st_size < 1000:
                raise RuntimeError("Downloaded video is unexpectedly small")
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
        self._update(job_id, status="completed", video_path=str(target),
                     finished_at=time.time(), bytes=target.stat().st_size)


def make_handler(worker: Worker, api_key: str):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code: int, data: dict) -> None:
            body = json_bytes(data)
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def authorized(self) -> bool:
            token = self.headers.get("X-API-Key", "")
            if api_key and not hmac.compare_digest(token, api_key):
                self.reply(401, {"error": "Missing or incorrect X-API-Key"})
                return False
            return True

        def do_GET(self):
            route = urlsplit(self.path).path
            if route == "/health":
                self.reply(200, {"status": "ok", "queued_jobs": worker.pending.qsize()})
                return
            if not self.authorized():
                return
            if route.startswith("/jobs/"):
                job_id = route[len("/jobs/"):]
                if not JOB_ID_RE.fullmatch(job_id):
                    self.reply(400, {"error": "Invalid job_id"})
                else:
                    record = worker.get(job_id)
                    self.reply(200 if record else 404,
                               record if record else {"error": "Unknown job_id"})
                return
            self.reply(404, {"error": "Unknown route"})

        def do_POST(self):
            if not self.authorized():
                return
            if urlsplit(self.path).path != "/jobs":
                self.reply(404, {"error": "Unknown route"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16384:
                    raise ValueError("JSON body must be 1-16384 bytes")
                body = json.loads(self.rfile.read(size))
                record, created = worker.submit(body)
                self.reply(202 if created else 200, record)
            except (ValueError, json.JSONDecodeError) as exc:
                self.reply(400, {"error": str(exc)})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Local ComfyUI Wan 2.2 worker for n8n")
    parser.add_argument("--host", default=os.environ.get("SHORTS_BIND_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--comfy-url", default=os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188"))
    parser.add_argument("--workflow", type=Path, default=ROOT / "workflow_api.json")
    parser.add_argument("--poll-seconds", type=float, default=3)
    parser.add_argument("--timeout-seconds", type=int, default=2400)
    args = parser.parse_args()
    key = os.environ.get("SHORTS_API_KEY", "")
    if args.host not in ("127.0.0.1", "localhost", "::1") and len(key) < 24:
        parser.error("Non-loopback binding requires SHORTS_API_KEY of at least 24 characters")
    workflow = json.loads(args.workflow.read_text(encoding="utf-8"))
    validate_workflow(workflow)
    worker = Worker(ROOT, workflow, args.comfy_url, args.poll_seconds, args.timeout_seconds)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(worker, key))
    print(f"Worker listening on http://{args.host}:{args.port}")
    print(f"ComfyUI: {args.comfy_url} | One GPU generation at a time")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping API listener. Queued/running GPU jobs may need manual inspection.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
