import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest

from plan_short import generate_project, topic_slug, validate_storyboard


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(size))
        assert payload["format"]["type"] == "object"
        assert payload["keep_alive"] == 0
        storyboard = {
            "title": "A short about planets",
            "narration": "Planetary rings are fascinating. " * 12,
            "scenes": [{"image_prompt": f"Different space image {n}",
                        "motion_prompt": f"Slow camera motion {n}"} for n in range(14)],
        }
        content = json.dumps({"response": json.dumps(storyboard)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


class PlannerTests(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(topic_slug("Saturn's Rings!?"), "saturn_s_rings")

    def test_invalid_storyboard(self):
        with self.assertRaises(ValueError):
            validate_storyboard({"title": "bad", "narration": "abc", "scenes": []})

    def test_ollama_creates_14_scenes(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            data = generate_project("Saturn's rings", f"http://127.0.0.1:{server.server_port}",
                                    "qwen2.5:7b-instruct", project_id="saturn-test")
            self.assertEqual(data["id"], "saturn-test")
            self.assertEqual(len(data["scenes"]), 14)
            self.assertEqual(data["scenes"][0]["id"], "01")
            self.assertIn("UNVERIFIED", data["fact_check_status"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
