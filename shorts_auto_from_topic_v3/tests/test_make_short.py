import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest

from make_short import image_seed, image_workflow, make_short, validate_image_workflow


class FakeImageAndVideoComfy(BaseHTTPRequestHandler):
    image_jobs = 0
    video_jobs = 0

    def log_message(self, *_):
        pass

    def respond(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        body = self.rfile.read(size)
        if self.path == "/prompt":
            graph = json.loads(body)["prompt"]
            if graph.get("7", {}).get("class_type") == "SaveImage":
                FakeImageAndVideoComfy.image_jobs += 1
                self.respond({"prompt_id": "image-123"})
            else:
                FakeImageAndVideoComfy.video_jobs += 1
                self.respond({"prompt_id": "video-123"})
        elif self.path == "/upload/image":
            self.respond({"name": "test_01.png", "type": "input"})
        else:
            self.respond({"error": "bad route"}, 404)

    def do_GET(self):
        if self.path == "/system_stats":
            self.respond({"system": {"os": "win32"}})
        elif self.path == "/models/checkpoints":
            self.respond(["sd_xl_base_1.0.safetensors"])
        elif self.path == "/history/image-123":
            self.respond({"image-123": {"status": {"status_str": "success", "completed": True},
                                       "outputs": {"7": {"images": [{"filename": "scene.png", "subfolder": "shorts", "type": "output"}]}}}})
        elif self.path == "/history/video-123":
            self.respond({"video-123": {"status": {"status_str": "success", "completed": True},
                                       "outputs": {"58": {"videos": [{"filename": "scene.mp4", "subfolder": "video", "type": "output"}]}}}})
        elif self.path.startswith("/view?"):
            data = b"MOCK_BINARY_MEDIA" * 120
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.respond({"error": "bad route"}, 404)


class ImageAutomationTests(unittest.TestCase):
    def test_sdxl_workflow_patch(self):
        path = Path(__file__).resolve().parents[1] / "sdxl_image_workflow_api.json"
        base = json.loads(path.read_text())
        validate_image_workflow(base)
        graph = image_workflow(base, "ice ring macro", "planet_01", 987)
        self.assertEqual(graph["2"]["inputs"]["text"], "ice ring macro")
        self.assertEqual(graph["5"]["inputs"]["seed"], 987)
        self.assertEqual(graph["4"]["inputs"]["width"], 768)
        self.assertEqual(graph["4"]["inputs"]["height"], 1344)
        self.assertEqual(image_seed("planet", "01"), image_seed("planet", "01"))
        self.assertNotEqual(image_seed("planet", "01"), image_seed("planet", "02"))

    def test_single_scene_and_resume(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            path.write_text(json.dumps({
                "id": "test_project", "narration": "A space fact.",
                "scenes": [{"id": "01", "image_prompt": "Saturn image",
                            "motion_prompt": "Slow camera pan", "image_filename": "unneeded.png"}],
            }))
            FakeImageAndVideoComfy.image_jobs = 0
            FakeImageAndVideoComfy.video_jobs = 0
            server = ThreadingHTTPServer(("127.0.0.1", 0), FakeImageAndVideoComfy)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                addr = f"http://127.0.0.1:{server.server_port}"
                make_short(path, comfy=addr, scene_id="01")
                outputs = Path(temp) / "projects" / "test_project"
                self.assertTrue((outputs / "stills" / "01.png").is_file())
                self.assertTrue((outputs / "clips" / "01.mp4").is_file())
                manifest = json.loads((outputs / "project_generated.json").read_text())
                self.assertEqual(manifest["scenes"][0]["image_filename"], "test_01.png")
                self.assertEqual(FakeImageAndVideoComfy.image_jobs, 1)
                self.assertEqual(FakeImageAndVideoComfy.video_jobs, 1)
                make_short(path, comfy=addr, scene_id="01")
                self.assertEqual(FakeImageAndVideoComfy.image_jobs, 1)
                self.assertEqual(FakeImageAndVideoComfy.video_jobs, 1)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
