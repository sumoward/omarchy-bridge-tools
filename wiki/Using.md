# Using Omarchy Bridge Tools

Click **♠ Bridge** in the Omarchy bar (or run `./scripts/launch.sh`) to open
`http://127.0.0.1:8795/`. Clicking the bar icon again while already running
re-opens the same local page cleanly.

## Setup and local data

Use Python 3.10 or later. No Python packages are required. For headless use,
run `./scripts/launch.sh --no-browser --port 0` and open the printed loopback URL
on the same machine.

- `BRIDGE_TOOLS_DATA`: override the session file (default
  `~/.local/share/omarchy-bridge-tools/data.json`).
- `BRIDGE_TOOLS_PORT`: override port `8795`; `--port` takes precedence and
  `0` chooses a free port.
- `BRIDGE_TOOLS_NO_BROWSER=1`: suppress automatic browser launch.

Removing the plugin leaves the session file and exports in place, and does
not stop an already-running server. Use Ctrl+C for a foreground server.

## 1. Duplicate Scorer
- Enter a **Board #** to automatically fill the official 16-board **Dealer**
  (`N/E/S/W`) and **Vulnerability** (`None/NS/EW/Both`). Uncheck *Auto-set
  vulnerability* if you want manual NV/Vul override.
- Pick **Pass** or **1–7**, strain (`♣ ♦ ♥ ♠ NT`), declarer, double (`None`,
  `X`, `XX`), and tricks taken (`0–13`) or quick result pills (`-4`..`+3`).
- Optionally enter a **Par / Datum** (NS score) to see live IMPs vs par.
- Click **+ Add to Traveller** to record the result with NS/EW pair numbers and
  opening lead, then **Next Board →** to advance.

## 2. Club Traveller & Standings
- Each board shows Dealer, Vulnerability, Butler datum, every table's contract,
  NS/EW scores, NS Matchpoints, NS percentage, NS Butler IMPs, and a delete
  (`✕`) button. A board with just one result is unscored.
- Use unique pair IDs across directions, including for pairs that change
  direction. New duplicate appearances on a board are blocked; existing
  duplicates in a backup are flagged for correction.
- **Pair Standings** ranks every pair automatically by overall **Matchpoint %**,
  alongside boards played, total MP / max MP, and cumulative Butler IMPs.
- Export **CSV**, export/import **JSON** session backups, or **Print**. Backups
  include the traveller, rubber pad, and convention card. Import replaces
  the sections supplied in the backup; export your current session first if
  you want to keep a copy.

## Saving with two tabs

A save from an older tab is blocked if another tab saved after it loaded or
last saved. The warning leaves your draft in the tab; until you resolve the
conflict, ordinary saves do not change the saved session.

- **Export draft** downloads the tab's current draft as a JSON backup without
  changing either version.
- **Reload latest** discards the tab's draft and loads the saved session.
  Export the draft first to keep it. If you edit this tab while the reload
  is in progress, it cancels the reload and keeps your draft.
- **Overwrite anyway** explicitly replaces the entire saved session with this
  tab's draft. If another tab saved again since the warning, the app warns
  again instead of replacing that newer version.

## 3. Rubber Bridge Pad
- Traditional We/They score sheet with above-the-line and below-the-line
  columns, game dividers, automatic vulnerability after Game 1, and automatic
  `+700` (2–0) or `+500` (2–1) rubber bonuses. Award honours to their holder's
  side: 100 for four trump honours, 150 for all five, or 150 for four aces
  in one hand at notrump.

## 4. Hand Evaluator & Quick Reference
- Enter cards per suit (e.g. `AKJ4`, `Q92`, `T85`, `K73`) to compute **HCP**,
  distribution & shortage points, **Losing Trick Count (LTC)**, balanced/unbalanced
  shape, and an **Acol** or **SAYC** opening guideline alongside the Duplicate
  scoring reference. Enter exactly 13 cards; use `T` or `10` for a ten.

## 5. Convention Card
- Load one-click templates (**Acol Weak NT**, **SAYC Strong NT**, **2/1 Game
  Forcing**, **Precision Club**) without losing the partnership name. Customize
  your agreements, save locally, export text, or **Print** the complete field
  contents in two columns.

## Quick CLI Commands

Run these from the checkout (for the installed plugin,
`~/.config/omarchy/plugins/io.github.sumoward.bridge-tools`). After
`pip install .`, `omarchy-bridge-tools` can replace `./scripts/launch.sh`.

```sh
./scripts/launch.sh --board 7
./scripts/launch.sh --score 4S --vul --result 1
./scripts/launch.sh --score 3NTx --tricks 9
./scripts/launch.sh --selftest
```
