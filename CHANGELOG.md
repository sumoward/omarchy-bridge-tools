# Changelog

All notable changes to Omarchy Bridge Tools are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- Prevent stale browser tabs from silently overwriting a newer saved session.
  Keep the unsaved draft and offer JSON export, reload, or explicit overwrite.
- Validate session imports and local JSON writes, serialize same-page saves,
  and surface failures without overwriting invalid session files. Require
  loopback Host/Origin headers where applicable and a JSON write content type.
- Neutralize formula-like CSV text cells and emit CRLF records without changing
  numeric scores.
- Apply correct Rubber Bridge honours to either side; show game separators
  and tied totals. Leave single-table travellers unscored, flag repeated
  pairs, and use consistent Butler rounding.
- Validate 13-card hands, correct the SAYC 2NT range, and clarify doubled
  undertricks and the game threshold in the reference.
- Preserve partnership names when applying a preset and print full field
  text. Add keyboard tab navigation, visible focus, and dark mode.
- Report CLI errors without tracebacks and use the actual port for a port-0
  launch. The plugin launcher runs its checkout rather than a global binary.

### Changed

- Require Python 3.10+. Document setup, headless use, recovery, accessibility,
  and contributions. CI now checks Bash, the manifest, embedded JavaScript,
  CSV output, and Python/JavaScript scoring parity.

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
