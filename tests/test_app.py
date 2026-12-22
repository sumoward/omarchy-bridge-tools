import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, "src")

from omarchy_bridge_tools.app import load_data, main, make_handler, save_data_atomic


class TestAppHttpAndCli(unittest.TestCase):
    def test_atomic_utf8_persistence_with_suit_symbols(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            payload = {
                "boards": [{"board": 1, "nsPair": "1", "ewPair": "2", "lead": "♠K", "ns": 420}],
                "convention": {"partnership": "♠ North & ♥ South"},
            }
            save_data_atomic(payload, path)
            loaded = load_data(path)
            self.assertEqual(loaded["boards"][0]["lead"], "♠K")
            self.assertEqual(loaded["convention"]["partnership"], "♠ North & ♥ South")

    def test_http_api_health_get_post_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(path))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health") as r:
                    health = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(health["ok"])
                    self.assertEqual(health["app"], "omarchy-bridge-tools")

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/data") as r:
                    got = json.loads(r.read().decode("utf-8"))
                    self.assertIn("data", got)
                    self.assertIn("Acol (Weak NT)", got["presets"])

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/data",
                    data=json.dumps({"boards": [{"board": 3, "lead": "♥A", "ns": 620}]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, 200)

                bad_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/data",
                    data=b"{not valid json",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(bad_req)
                self.assertEqual(ctx.exception.code, 400)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_cli_selftest_board_and_quick_score(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--selftest"]), 0)
            self.assertEqual(main(["--board", "7"]), 0)
            self.assertEqual(main(["--score", "4S", "--vul", "--result", "1"]), 0)
        out = buf.getvalue()
        self.assertIn("selftest: PASS", out)
        self.assertIn("Dealer S, Vulnerability Both", out)
        self.assertIn("+650", out)


if __name__ == "__main__":
    unittest.main()
