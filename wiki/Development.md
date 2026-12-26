# Development

Python 3.10+, standard library only at runtime. Install Node.js to run the
browser parity tests; they are skipped locally if Node is unavailable.

## Layout

```text
src/omarchy_bridge_tools/
  __init__.py    version (0.2.0)
  __main__.py    python3 -m omarchy_bridge_tools
  scoring.py     pure Laws of Duplicate & Rubber Bridge engine, 16-board cycle,
                 IMPs, Butler datum, Cross-IMPs, Matchpoints, Pair Standings, Hand Evaluator
  app.py         localhost HTTP server (/api/health, /api/data), atomic UTF-8 storage,
                 XSS-safe FT-styled UI, single-instance launcher, and CLI
tests/
  test_scoring.py  unit tests for duplicate/rubber scoring, board cycle, IMPs, MP, standings, hand eval
  test_app.py      HTTP API, atomic UTF-8 storage, error handling, and CLI tests
  test_browser.py browser scoring parity, CSV, and session handling via Node
scripts/launch.sh  executable launcher (uses the checkout; no pip install needed)
BarWidget.qml      Omarchy bar launcher tile
manifest.json      Omarchy plugin manifest (io.github.sumoward.bridge-tools)
.github/workflows/ci.yml   Python 3.10–3.13, unittest, CLI, Bash, manifest, and JS checks
```

## Running Tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m py_compile src/omarchy_bridge_tools/*.py tests/*.py
bash -n scripts/launch.sh
python3 -m json.tool manifest.json >/dev/null
PYTHONPATH=src python3 -c 'from omarchy_bridge_tools.app import HTML; print(HTML.split("<script>")[1].split("</script>")[0])' | node --check
PYTHONPATH=src python3 -m omarchy_bridge_tools --selftest
```

## HTTP API

Served on `127.0.0.1` only; requests with a non-loopback Host get `403`.

| Request | Response |
| --- | --- |
| `GET /` or `/index.html` | The web app. |
| `GET /api/health` | `{"ok": true, "app": "omarchy-bridge-tools", "version": "…"}` |
| `GET /api/data` | `{"data": …, "presets": …}`; `data.revision` is an integer (0 for a new or legacy session). Returns `500` if the file cannot be read or is invalid. |
| `POST /api/data` | Replaces the session from a JSON body (`Content-Type: application/json`); returns `{"status": "ok", "revision": …}` with the incremented revision. |

Send the last read or saved revision as `expectedRevision` (`baseRevision`
is also accepted). A non-integer or mismatching revision returns `409` with
`{"error": "conflict", "message": …, "currentRevision": …}` and leaves the
file unchanged. Omitting the precondition remains supported for older direct
API callers and makes their writes unconditional. The server manages the
stored revision and never persists either precondition field.

A rejected write returns `400` (invalid data or `Content-Length`), `403` (Host
or Origin), `413` (over 1 MiB), `415` (content type), or `500` (the file could
not be read or saved).

## Security & Storage Notes

- Local server binds to `127.0.0.1`, verifies loopback Host and any Origin
  supplied for writes, validates session JSON, and enforces a 1 MiB POST cap.
  It serializes file access, writes atomically in UTF-8, and leaves unreadable
  or invalid files alone. It holds an exclusive lock on a sidecar
  `<data_path>.lock` file while comparing revisions and writing, even when
  multiple server processes share the same data file. Each tab queues saves,
  keeps its draft on conflict, and lets the user
  export it, reload the saved session, or explicitly overwrite it if the
  revision has not changed again.
- All user-entered data in the web UI is rendered exclusively via DOM
  `textContent` / `.value` (never raw `innerHTML`).
