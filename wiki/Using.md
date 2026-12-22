# Using Omarchy Bridge Tools

Click **♠ Bridge** in the Omarchy bar (or run `./scripts/launch.sh`) to open
`http://127.0.0.1:8795/`. Clicking the bar icon again while already running
re-opens the same local page cleanly.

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
  NS/EW scores, Matchpoints, %, Butler IMPs, and a delete (`✕`) button.
- **Pair Standings** ranks every pair automatically by overall **Matchpoint %**,
  alongside boards played, total MP / max MP, and cumulative Butler IMPs.
- Export RFC-4180 **CSV**, export/import **JSON** session backups, or **Print**.

## 3. Rubber Bridge Pad
- Traditional We/They score sheet with above-the-line and below-the-line
  columns, Honours (`100` / `150`), automatic vulnerability after Game 1, and
  automatic `+700` (2–0) or `+500` (2–1) rubber bonuses.

## 4. Hand Evaluator & Quick Reference
- Enter cards per suit (e.g. `AKJ4`, `Q92`, `T85`, `K73`) to compute **HCP**,
  distribution & shortage points, **Losing Trick Count (LTC)**, balanced/unbalanced
  shape, and an **Acol** or **SAYC** opening bid suggestion alongside a full
  Duplicate scoring cheat sheet.

## 5. Convention Card
- Load one-click templates (**Acol Weak NT**, **SAYC Strong NT**, **2/1 Game
  Forcing**, **Precision Club**), customize your agreements, save locally,
  export text, or **Print** in a clean 2-column layout.

## Quick CLI Commands

```sh
omarchy-bridge-tools --board 7
omarchy-bridge-tools --score 4S --vul --result 1
omarchy-bridge-tools --score 3NTx --tricks 9
omarchy-bridge-tools --selftest
```
