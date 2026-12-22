# Changelog

All notable changes to Omarchy Bridge Tools are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-22

### Fixed

- **Security (Stored XSS):** Replaced raw `innerHTML` string interpolation in the
  Traveller and Convention Card views with safe DOM text-node construction.
- **Server crash on repeat click:** Added `/api/health` single-instance
  detection so clicking the bar widget while already running opens the existing
  localhost URL instead of failing with `Address already in use`.
- **`duplicate_score(..., tricks=...)` default-argument bug:** Fixed `result=0`
  silently overriding an explicit `tricks` argument, added strict `0..13` trick
  validation, and removed dead code in `imps()`.
- **UTF-8 & atomic persistence:** Switched data reads/writes to explicit UTF-8
  atomic temp-file swaps (fixing `♠ ♥ ♦ ♣` encoding errors on non-UTF-8
  locales), added a 1 MiB POST size limit, JSON error handling (`400`), and
  localhost `Host` header validation (`403`).
- **Omarchy plugin launch:** Fixed `BarWidget.qml` and `scripts/launch.sh`
  (now executable `100755`) so the plugin runs cleanly straight from
  `omarchy plugin add` without requiring a separate `pip install`.
- **CSV export & UX:** Properly RFC-4180 escaped CSV output with full contract/
  result/vul/score columns; replaced blocking `alert()` dialogs with a subtle
  toast notification.
- **Repo hygiene:** Removed committed `__pycache__/*.pyc` files, added
  `.gitignore`, and added `.github/workflows/ci.yml`.

### Added

- **Passed Out** board support (`Pass` / `level=0`).
- **Official 16-board Duplicate Dealer & Vulnerability** auto-calculator
  (`board_info()`, `is_vulnerable()`, and auto-vul checkbox in the UI).
- **Ranked Pair Standings** by Matchpoint %, **Butler datum & IMPs**, per-row
  entry deletion, and **JSON import** on the Traveller tab.
- **Traditional Rubber Bridge Pad** (We/They above & below the line, Honours
  100/150, automatic game/vulnerability tracking, 2-0 / 2-1 rubber bonuses).
- **Hand Evaluator & Quick Reference** (HCP, length/shortage points, Losing
  Trick Count, Acol/SAYC opening suggestion, and Duplicate scoring table).
- **Convention Card system presets** (Acol Weak NT, SAYC Strong NT, 2/1 Game
  Forcing, Precision Club) and 2-column print styling.
- **CLI utilities:** `--score`, `--board`, `--port`, `--no-browser`,
  `--selftest`, and `--version`.

## [0.1.0] - 2026-12-22

- Initial release: duplicate scorer, basic traveller, editable Acol convention
  card, and Omarchy bar widget.
