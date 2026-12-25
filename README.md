# Omarchy Bridge Tools ♠

[![CI](https://github.com/sumoward/omarchy-bridge-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/sumoward/omarchy-bridge-tools/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Offline **Duplicate & Rubber Bridge scorer, club traveller with ranked
standings & Butler IMPs, hand evaluator, and printable convention card** in one
zero-dependency [Omarchy](https://omarchy.org/) plugin. Python 3.10+ standard
library only — no accounts, no tracking, no network beyond `127.0.0.1`.

![Bridge Tools](assets/screenshot.png)

## Features

- **Duplicate Scorer** — Passed Out + Levels 1–7, coloured suit buttons (`♣ ♦ ♥ ♠ NT`),
  Declarer, Undoubled/X/XX, quick result pills synced with tricks (0–13),
  **automatic 16-board Dealer & Vulnerability**, itemized score breakdown, and
  IMPs vs Par/Datum.
- **Club Traveller & Standings** — per-board results with Dealer/Vul, Butler
  datum & IMPs, Matchpoints & %, per-row delete, **ranked Pair Standings by
  Matchpoint %**, RFC-4180 CSV export, JSON backup/import, and print layout.
- **Traditional Rubber Bridge Pad** — classic We/They above-the-line &
  below-the-line pad with Honours (100/150), automatic Game/Vulnerability
  tracking, and 2-0 (`+700`) / 2-1 (`+500`) rubber bonuses.
- **Hand Evaluator & Cheat Sheet** — HCP, distribution & shortage points,
  Losing Trick Count (LTC), Acol / SAYC opening suggestion, and an instant
  Duplicate scoring reference table.
- **Partnership Convention Card** — one-click presets (**Acol Weak NT**,
  **SAYC Strong NT**, **2/1 Game Forcing**, **Precision Club**), editable
  agreements, print-ready 2-column layout, and text export.
- **Quick CLI helpers** — score any contract or look up board vulnerability
  directly in the terminal.

## Install and remove (Omarchy)

```sh
omarchy plugin add https://github.com/sumoward/omarchy-bridge-tools.git --enable
omarchy plugin remove io.github.sumoward.bridge-tools
```

Clicking **♠ Bridge** in the bar launches `scripts/launch.sh` (works even
without `pip install`). If the local server is already running on port `8795`,
clicking the icon again cleanly opens the existing page instead of colliding.
Removing the plugin removes the widget and its checkout, not your local data
or exported backups. It does not stop an already-running server; stop a
foreground server with Ctrl+C, or stop the process if the bar launched it.

## Run & CLI usage

```sh
./scripts/launch.sh                                    # launch app at http://127.0.0.1:8795/
./scripts/launch.sh --no-browser --port 0              # headless; use the printed URL
PYTHONPATH=src python3 -m omarchy_bridge_tools --board 7
PYTHONPATH=src python3 -m omarchy_bridge_tools --score 4S --vul --result 1
PYTHONPATH=src python3 -m omarchy_bridge_tools --selftest
```

Data is saved atomically (UTF-8). These settings apply to both the launcher and
the Python entry point:

| Environment variable | Meaning |
| --- | --- |
| `BRIDGE_TOOLS_DATA` | Session file path (default: `~/.local/share/omarchy-bridge-tools/data.json`). |
| `BRIDGE_TOOLS_PORT` | Local port (default: `8795`); override with `--port`. Use `0` to let the OS choose a free port. |
| `BRIDGE_TOOLS_NO_BROWSER` | Set to `1` to suppress automatic browser launch, like `--no-browser`. |

For headless use, open the printed URL on the **same machine**. Import and export
JSON from the Traveller tab to back up the full session, including the rubber
pad and convention card.

If another tab saves first, this tab keeps your draft and warns instead of
overwriting the saved session. Use **Export draft** to keep a JSON copy,
**Reload latest** to discard the draft and load the saved session, or
**Overwrite anyway** to explicitly replace the saved session with this draft.

## Development & Tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Install Node.js to run the embedded JavaScript tests locally; CI runs them by
default. The app itself does not need Node.

See the [wiki](wiki/Home.md) and [CHANGELOG.md](CHANGELOG.md).

## Licence

MIT © 2026 Brian Ward. See [LICENSE](LICENSE).
