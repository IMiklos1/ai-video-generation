import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from shorts_worker import Worker, make_handler, make_prompt, validate_job, validate_workflow


BASE = json.loads((Path(__file__).resolve().parents[1] / "workflow_api.json").read_text())


class FakeComfy(BaseHTTPRequestHandler):
    received = None

    def log_message(self, *_):
        pass

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        FakeComfy.received = json.loads(self.rfile.read(size))
        self.send_json({"prompt_id": "fake-prompt-123"})

    def do_GET(self):
        if self.path.startswith("/history/"):
            self.send_json({"fake-prompt-123": {
                "status": {"status_str": "success", "completed": True},
                "outputs": {"58": {"videos": [{"filename": "test.mp4", "subfolder": "video", "type": "output"}]}}
            }})
        elif self.path.startswith("/view?"):
            body = b"FAKE_MP4_BYTES" * 400
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_json({"error": "missing"}, 404)

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class WorkerTests(unittest.TestCase):
    def test_workflow_mapping(self):
        validate_workflow(BASE)
        modified = make_prompt(BASE, {"job_id": "unit-1", "prompt": "test move",
                                      "image_filename": "test.png", "seed": 1234})
        self.assertEqual(modified["6"]["inputs"]["text"], "test move")
        self.assertEqual(modified["56"]["inputs"]["image"], "test.png")
        self.assertEqual(modified["3"]["inputs"]["seed"], 1234)
        self.assertEqual(modified["58"]["inputs"]["filename_prefix"], "video/Shorts_unit-1")
        self.assertEqual(modified["55"]["inputs"]["length"], 49)
        self.assertEqual(BASE["6"]["inputs"]["text"].startswith("A cinematic"), True)

    def test_job_validation(self):
        valid = {"job_id": "abc-001", "prompt": "hello", "image_filename": "image.png"}
        self.assertEqual(validate_job(valid), valid)
        with self.assertRaises(ValueError):
            validate_job({**valid, "image_filename": "..\\secret.png"})
        with self.assertRaises(ValueError):
            validate_job({**valid, "job_id": "../oops"})
        with self.assertRaises(ValueError):
            validate_job({**valid, "seed": True})

    def test_http_submit_and_complete(self):
        with tempfile.TemporaryDirectory() as temp:
            comfy = ThreadingHTTPServer(("127.0.0.1", 0), FakeComfy)
            threading.Thread(target=comfy.serve_forever, daemon=True).start()
            worker = Worker(Path(temp), BASE, f"http://127.0.0.1:{comfy.server_port}",
                            poll_seconds=0.01, timeout_seconds=5)
            api = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(worker, "test-secret"))
            threading.Thread(target=api.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{api.server_port}/jobs"
                body = json.dumps({"job_id": "saturn-001", "prompt": "hello Saturn",
                                   "image_filename": "gemini-nano-banana-01.png"}).encode()
                req = Request(url, data=body, headers={"Content-Type": "application/json",
                                                       "X-API-Key": "test-secret"}, method="POST")
                with urlopen(req, timeout=2) as response:
                    self.assertEqual(response.status, 202)
                with urlopen(req, timeout=2) as response:
                    self.assertEqual(response.status, 200)  # duplicate is idempotent
                with self.assertRaises(HTTPError) as unauthorized:
                    urlopen(url + "/saturn-001", timeout=2)
                self.assertEqual(unauthorized.exception.code, 401)
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    state = worker.get("saturn-001")
                    if state["status"] in ("completed", "failed"):
                        break
                    time.sleep(0.03)
                self.assertEqual(state["status"], "completed", state)
                self.assertTrue(Path(state["video_path"]).exists())
                self.assertEqual(FakeComfy.received["prompt"]["6"]["inputs"]["text"],
                                 "hello Saturn")
                self.assertEqual(FakeComfy.received["prompt"]["55"]["inputs"]["width"], 512)
            finally:
                api.shutdown()
                api.server_close()
                comfy.shutdown()
                comfy.server_close()


if __name__ == "__main__":
    unittest.main()
