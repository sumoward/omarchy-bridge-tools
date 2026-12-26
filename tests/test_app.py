import fcntl
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, "src")

from omarchy_bridge_tools import app
from omarchy_bridge_tools.app import load_data, main, make_handler, save_data_atomic
from omarchy_bridge_tools.scoring import butler_datum


@contextmanager
def running_server(path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(path))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def json_response(url, *, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        response = urllib.request.urlopen(request, timeout=2)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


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

    def test_http_requires_local_host_and_json_posts(self):
        with tempfile.TemporaryDirectory() as tmp, running_server(Path(tmp) / "data.json") as url:
            for host in ("127.0.0.1", "localhost", "LOCALHOST:8795", "[::1]", "[::1]:8795"):
                with self.subTest(host=host):
                    self.assertEqual(json_response(url + "/api/health", headers={"Host": host})[0], 200)
            for host in ("", "example.com", "127.0.0.1:65536", "[::1]:bad"):
                with self.subTest(host=host):
                    self.assertEqual(json_response(url + "/api/health", headers={"Host": host})[0], 403)
            for headers in ({}, {"Content-Type": "text/plain"}, {"Content-Type": "application/jsonp"}):
                with self.subTest(headers=headers):
                    status, body = json_response(url + "/api/data", data=b"{}", headers=headers)
                    self.assertEqual((status, body["error"]), (415, "Content-Type must be application/json"))
            for origin, expected in [("https://example.com", 403), ("null", 403), ("", 403),
                                     ("http://localhost:1234", 200), ("https://127.0.0.1", 200),
                                     ("http://[::1]:8795", 200)]:
                with self.subTest(origin=origin):
                    headers = {"Content-Type": "application/json; charset=utf-8", "Origin": origin}
                    self.assertEqual(json_response(url + "/api/data", data=b"{}", headers=headers)[0], expected)

    def test_payload_normalizes_defaults_without_dropping_unknown_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            with running_server(path) as url:
                payload = {
                    "boards": [{"board": 1, "ns": 420}],
                    "traveller": {"1": [{"futureField": 3}]},
                    "rubber": {"history": [], "futureRubber": True},
                    "conventions": {"partnership": "North & South", "futureConvention": {}},
                    "convention": {"partnership": "♠ North & South"},
                    "future": [{"extra": 1}],
                }
                headers = {"Content-Type": "application/json"}
                self.assertEqual(json_response(url + "/api/data", data=json.dumps(payload).encode(), headers=headers)[0], 200)
                status, result = json_response(url + "/api/data")
                self.assertEqual(status, 200)
                data = result["data"]
                for key in ("boards", "traveller", "conventions", "future"):
                    self.assertEqual(data[key], payload[key])
                self.assertEqual(data["rubber"]["weGames"], 0)
                self.assertTrue(data["rubber"]["futureRubber"])
                self.assertEqual(data["convention"]["partnership"], "♠ North & South")
                self.assertIn("system", data["convention"])
                self.assertEqual(load_data(path), data)

    def test_session_revisions_protect_stale_writes(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "data.json"
                if legacy:
                    path.write_text('{"boards":[{"board":7}]}', encoding="utf-8")
                with running_server(path) as url:
                    url += "/api/data"

                    def post(**data):
                        return json_response(url, data=json.dumps(data).encode(),
                                             headers={"Content-Type": "application/json"})

                    status, initial = json_response(url)
                    self.assertEqual(status, 200)
                    self.assertEqual(initial["data"]["revision"], 0)
                    self.assertEqual(initial["data"]["boards"], [{"board": 7}] if legacy else [])
                    self.assertEqual(post(boards=[{"board": 1}], expectedRevision=0, revision=99),
                                     (200, {"status": "ok", "revision": 1}))
                    saved = path.read_bytes()
                    for stale in (0, True, "1", 1.0, None):
                        with self.subTest(expected=stale):
                            status, conflict = post(boards=[{"board": 2}], expectedRevision=stale)
                            self.assertEqual(status, 409)
                            self.assertEqual(conflict["error"], "conflict")
                            self.assertTrue(conflict["message"])
                            self.assertEqual(conflict["currentRevision"], 1)
                            self.assertEqual(path.read_bytes(), saved)
                    status, latest = json_response(url)
                    self.assertEqual(status, 200)
                    self.assertEqual(latest["data"]["boards"], [{"board": 1}])
                    self.assertEqual(post(boards=[{"board": 2}], expectedRevision=latest["data"]["revision"]),
                                     (200, {"status": "ok", "revision": 2}))
                    self.assertEqual(post(boards=[], baseRevision=1)[0], 409)
                    self.assertEqual(post(boards=[], baseRevision=2),
                                     (200, {"status": "ok", "revision": 3}))
                    self.assertEqual(post(boards=[]), (200, {"status": "ok", "revision": 4}))
                    persisted = json.loads(path.read_bytes())
                    self.assertEqual(persisted["revision"], 4)
                    self.assertEqual(persisted["boards"], [])
                    self.assertNotIn("expectedRevision", json.loads(saved))
                    self.assertNotIn("expectedRevision", persisted)
                    self.assertNotIn("baseRevision", persisted)

    def test_invalid_post_returns_json_error_without_changing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            save_data_atomic({"boards": [{"board": 1, "ns": 420}]}, path)
            original = path.read_bytes()
            with running_server(path) as url:
                cases = [
                    (b"", "Expecting value"), (b"[]", "JSON object"),
                    (b'{"boards":[null]}', "boards[0] must be an object"),
                    (b'{"traveller":[]}', "traveller must be an object"),
                    (b'{"traveller":{"0":[]}}', "positive board numbers"),
                    (b'{"traveller":{"1":[1]}}', "traveller[1][0] must be an object"),
                    (b'{"rubber":{"history":{}}}', "history list"),
                    (b'{"rubber":{"history":[null]}}', "rubber.history[0]"),
                    (b'{"convention":[]}', "convention must be an object"),
                    (b'{"conventions":[]}', "conventions must be an object"),
                    (b'{"future":1e999}', "JSON numbers must be finite"),
                ]
                for payload, error in cases:
                    with self.subTest(payload=payload):
                        status, result = json_response(url + "/api/data", data=payload, headers={"Content-Type": "application/json"})
                        self.assertEqual(status, 400)
                        self.assertIn(error, result["error"])
                        self.assertEqual(path.read_bytes(), original)

    def test_invalid_or_unreadable_file_is_left_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            self.assertEqual(load_data(path)["boards"], [])
            with running_server(path) as url:
                for raw in (b"{", b'{"boards":[null]}', b"\xff"):
                    with self.subTest(raw=raw):
                        path.write_bytes(raw)
                        status, result = json_response(url + "/api/data")
                        self.assertEqual(status, 500)
                        self.assertIn("left untouched", result["error"])
                        self.assertEqual(json_response(url + "/api/data", data=b"{}", headers={"Content-Type": "application/json"})[0], 500)
                        self.assertEqual(path.read_bytes(), raw)
                with patch.object(Path, "read_text", side_effect=PermissionError("permission denied")):
                    status, result = json_response(url + "/api/data")
                self.assertEqual(status, 500)
                self.assertIn("Could not read the existing session file", result["error"])

    def test_file_read_and_replace_hold_the_same_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            read_text = Path.read_text
            replace_file = app._replace_data_file

            def checked_read(target, **kwargs):
                self.assertTrue(app.DATA_LOCK.locked())
                return read_text(target, **kwargs)

            def checked_replace(target, payload):
                self.assertTrue(app.DATA_LOCK.locked())
                replace_file(target, payload)

            with patch.object(Path, "read_text", checked_read), patch.object(app, "_replace_data_file", checked_replace):
                save_data_atomic({}, path)
                self.assertEqual(load_data(path)["boards"], [])

    def test_save_waits_for_another_process_and_rechecks_revision(self):
        writer = """
import sys
from pathlib import Path
from omarchy_bridge_tools.app import SaveConflict, save_data_atomic

print("ready", flush=True)
try:
    save_data_atomic({"boards": [{"board": 2}], "expectedRevision": 0}, Path(sys.argv[1]))
except SaveConflict as exc:
    print(f"conflict at revision {exc.current_revision}")
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            lock_path = path.with_name(path.name + ".lock")
            with lock_path.open("a") as lock_file:
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                with subprocess.Popen(
                    [sys.executable, "-c", writer, str(path)],
                    env={**os.environ, "PYTHONPATH": "src"},
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                ) as process:
                    try:
                        self.assertEqual(process.stdout.readline().strip(), "ready")
                        with self.assertRaises(subprocess.TimeoutExpired):
                            process.wait(timeout=0.2)
                        self.assertFalse(path.exists())
                        original = '{"revision":1,"boards":[{"board":1}]}'
                        path.write_text(original, encoding="utf-8")
                    finally:
                        fcntl.flock(lock_file, fcntl.LOCK_UN)
                    stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 0, stderr)
            self.assertEqual(stdout.strip(), "conflict at revision 1")
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_cli_invalid_input_exits_without_traceback(self):
        for args, message in [
            (["--board", "0"], "positive integer"),
            (["--score", "4J"], "Cannot parse contract"),
            (["--score", "7S", "--result", "1"], "impossible"),
            (["--score", "4S", "--tricks", "14"], "between 0 and 13"),
            (["--score", "Pass", "--tricks", "0"], "passed-out contract"),
            (["--port", "-1"], "between 0 and 65535"),
            (["--port", "65536"], "between 0 and 65535"),
        ]:
            with self.subTest(args=args):
                process = subprocess.run([sys.executable, "-m", "omarchy_bridge_tools", *args],
                                         text=True, capture_output=True, check=False, env={**os.environ, "PYTHONPATH": "src"})
                self.assertNotEqual(process.returncode, 0)
                self.assertIn(message, process.stderr)
                self.assertNotIn("Traceback", process.stderr)
        with patch.dict(os.environ, {"BRIDGE_TOOLS_PORT": "bad"}), redirect_stderr(io.StringIO()) as stderr:
            with self.assertRaises(SystemExit):
                main([])
        self.assertIn("invalid int value", stderr.getvalue())

    def test_cli_bind_error_and_ephemeral_url(self):
        with socket.socket() as listener, patch.object(app, "_server_already_running", return_value=False):
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit) as exc:
                main(["--no-browser", "--port", str(port)])
        self.assertEqual(exc.exception.code, 1)
        self.assertIn(f"could not bind to 127.0.0.1:{port}", stderr.getvalue())
        with patch.dict(os.environ, {"BRIDGE_TOOLS_NO_BROWSER": "0"}), patch.object(app.webbrowser, "open") as browser:
            with patch.object(ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt), redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(main(["--port", "0"]), 0)
        line = stdout.getvalue().splitlines()[0]
        self.assertRegex(line, r"Bridge Tools http://127\.0\.0\.1:[1-9][0-9]*/")
        browser.assert_called_once_with(line.removeprefix("Bridge Tools "))

    def test_launcher_uses_checkout_instead_of_a_path_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = Path(tmp) / "omarchy-bridge-tools"
            stale.write_text("#!/bin/sh\nexit 42\n", encoding="utf-8")
            stale.chmod(0o755)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", "PYTHON_BIN": sys.executable}
            launcher = Path("scripts/launch.sh").resolve()
            process = subprocess.run([str(launcher), "--version"], cwd=tmp, env=env,
                                     text=True, capture_output=True, check=False)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("omarchy-bridge-tools", process.stdout)

    @unittest.skipUnless(shutil.which("node"), "Node is optional for embedded JavaScript checks")
    def test_browser_butler_parity_and_rubber_outcome(self):
        html = app.HTML
        script = html[html.index("  function butlerDatum"):html.index("  function formatContract")]
        script += html[html.index("  function rubberOutcome"):html.index("  function renderRubber")]
        boards = [[], [10, 40], [-10, -40], [-30, 20], [-50, 10, 40, 90, 100]]
        script += f"console.log(JSON.stringify([{json.dumps(boards)}.map(butlerDatum), "
        script += "[rubberOutcome(700, 700), rubberOutcome(710, 700), rubberOutcome(700, 710)]]));"
        datum, outcomes = json.loads(subprocess.check_output(["node", "-e", script], text=True))
        self.assertEqual(datum, [butler_datum(scores) for scores in boards])
        self.assertEqual(outcomes, ["Tie", "We win by 10", "They win by 10"])


if __name__ == "__main__":
    unittest.main()
