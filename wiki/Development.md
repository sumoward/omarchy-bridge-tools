# Development

Python 3.10+, standard library only — no external runtime or test dependencies.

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
scripts/launch.sh  executable Omarchy launcher (PYTHONPATH fallback, no pip install needed)
BarWidget.qml      Omarchy bar launcher tile
manifest.json      Omarchy plugin manifest (io.github.sumoward.bridge-tools)
.github/workflows/ci.yml   syntax, unittest, selftest, and CLI checks on Python 3.10–3.13
```

## Running Tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m omarchy_bridge_tools --selftest
```

## Security & Storage Notes

- Local server binds strictly to `127.0.0.1`, verifies localhost `Host` headers,
  enforces a 1 MiB POST cap, and writes `data.json` atomically in UTF-8.
- All user-entered data in the web UI is rendered exclusively via DOM
  `textContent` / `.value` (never raw `innerHTML`).
