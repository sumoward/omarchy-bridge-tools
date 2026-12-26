"""Local offline Bridge Tools web app & CLI (Python 3 stdlib only).

Features:
- Duplicate Bridge Scorer (Passed Out, 1-7, X/XX, auto Board Dealer/Vul, itemized breakdown, IMPs vs Par)
- Club Traveller & Ranked Standings (per-board MP/%/Butler IMPs, row delete, RFC-4180 CSV export, JSON import/export)
- Traditional Rubber Bridge Score Pad (We/They, below/above line, honours, automatic game/vul/rubber bonuses)
- Hand Evaluator (HCP, distribution, Losing Trick Count, Acol/SAYC opening guide) + Scoring Cheat Sheet
- Editable Convention Card with System Presets (Acol, SAYC, 2/1 GF, Precision), XSS-safe rendering, print & export
"""

from __future__ import annotations

import argparse
import copy
import fcntl
import json
import math
import os
import re
import sys
import tempfile
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from .scoring import (
    IMP_BOUNDS,
    board_info,
    butler_datum,
    duplicate_score,
    duplicate_score_breakdown,
    evaluate_hand,
    imps,
    is_vulnerable,
    matchpoints,
    pair_standings,
    parse_contract,
    rubber_score,
)

MAX_POST_BYTES = 1024 * 1024  # 1 MiB safety cap
DATA_LOCK = threading.Lock()
LOCAL_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?", re.IGNORECASE | re.ASCII)

DATA = Path(
    os.environ.get(
        "BRIDGE_TOOLS_DATA",
        Path.home() / ".local" / "share" / "omarchy-bridge-tools" / "data.json",
    )
)

CONVENTION_PRESETS: dict[str, dict[str, str]] = {
    "Acol (Weak NT)": {
        "partnership": "Brian & Partner",
        "system": "Acol",
        "ntRange": "12–14 (all seats & vulnerabilities)",
        "majors": "4-card majors",
        "openings": "1NT 12–14; 2C strong (23+ or 8+ playing tricks); 2D/2H/2S weak (6–10, 6-card); 2NT 20–22",
        "responses": "Stayman, Jacoby transfers over 1NT; limit raises; 4th suit forcing; splinters",
        "overcalls": "Natural 8–16; 1NT 15–18; Michaels cue-bid; Unusual 2NT",
        "doubles": "Takeout through 4H; negative through 3S; penalty doubles of 1NT",
        "slam": "RKCB 1430; Italian cue bids; Gerber over 1NT/2NT",
        "carding": "4th highest leads; high encouraging attitude; standard count; Smith peters vs NT",
        "notes": "Editable — tailor to your partnership agreements.",
    },
    "SAYC (Strong NT)": {
        "partnership": "North & South",
        "system": "SAYC (Standard American Yellow Card)",
        "ntRange": "15–17 (balanced)",
        "majors": "5-card majors",
        "openings": "Better minor (3+); 1H/1S 5+ cards; 1NT 15–17; 2C strong (22+); 2D/2H/2S weak; 2NT 20–21",
        "responses": "Stayman, Jacoby transfers, Texas transfers; Jacoby 2NT; Drury; limit raises",
        "overcalls": "Natural 8–16; 1NT 15–18; Michaels; Unusual 2NT",
        "doubles": "Takeout through 4H; negative through 2S; responsive doubles",
        "slam": "Blackwood / RKCB 1430; Gerber over NT; cue bids",
        "carding": "4th highest vs NT & suits; top of sequence; standard attitude & count",
        "notes": "Standard American Yellow Card baseline.",
    },
    "2/1 Game Forcing": {
        "partnership": "North & South",
        "system": "2/1 Game Forcing",
        "ntRange": "15–17 (may include 5-card major)",
        "majors": "5-card majors, forcing 1NT response",
        "openings": "1C/1D 3+; 1H/1S 5+; 1NT 15–17; 2C strong; 2D/2H/2S weak; 2NT 20–21",
        "responses": "2/1 unconditional GF; 1NT forcing; Bergen raises; Jacoby 2NT; 2-way New Minor Forcing",
        "overcalls": "Sound 1-level, constructive 2-level; 1NT 15–18; Michaels; Unusual 2NT",
        "doubles": "Takeout; negative through 3S; support doubles through 2H",
        "slam": "RKCB 1430 with DOPI/ROPI; control-showing cue bids; Quantitative 4NT",
        "carding": "UDCA (upside-down count & attitude); 4th highest; Lavinthal discards",
        "notes": "Modern tournament 2/1 framework.",
    },
    "Precision (Strong 1C)": {
        "partnership": "North & South",
        "system": "Precision Club",
        "ntRange": "14–16 (1st/2nd/3rd NV), 15–17 (3rd V/4th)",
        "majors": "5-card majors (limited 11–15 HCP)",
        "openings": "1C 16+ artificial; 1D 2+ nebulous (11–15); 1H/1S 5+ (11–15); 2C 6+ clubs (11–15); 2D 3-suited short D",
        "responses": "1D 0–7 negative over 1C; Stayman & transfers; 2D asking bid over 2C",
        "overcalls": "Natural; 1NT 15–18; Michaels; Unusual 2NT",
        "doubles": "Takeout; negative through 3S; support doubles",
        "slam": "RKCB 1430; control asking; cue bids",
        "carding": "UDCA; 3rd/5th leads vs suits; 4th highest vs NT",
        "notes": "Classic Precision strong-club structure.",
    },
}

DEFAULT_DATA: dict = {
    "revision": 0,
    "boards": [],
    "rubber": {
        "weGames": 0,
        "theyGames": 0,
        "weBelow": 0,
        "theyBelow": 0,
        "weAbove": 0,
        "theyAbove": 0,
        "history": [],
        "finished": False,
    },
    "convention": copy.deepcopy(CONVENTION_PRESETS["Acol (Weak NT)"]),
}

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Omarchy Bridge Tools</title>
<style>
:root {
  --paper: #fff1e5; --card: #fff8f0; --ink: #33302e; --muted: #66605c;
  --claret: #990f3d; --teal: #0d7680; --teal-dark: #095961;
  --rule: #d8c3b0; --red: #b5122b; --black: #1f1e1d; --soft: #f5e6d8;
  --input: #fff; --pad: #fffdf9; --input-rule: #bfa996; --focus: #095961;
  --vul-paper: #fbe2e6; --vul-rule: #e6aeb8;
}
@media screen and (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --paper: #211d1a; --card: #2c2522; --ink: #fbe8da; --muted: #d7beb1;
    --claret: #a9345c; --teal: #176970; --teal-dark: #10535b;
    --rule: #665048; --red: #ff9aac; --black: #fbe8da; --soft: #412f2b;
    --input: #201a18; --pad: #241e1c; --input-rule: #9a7e70; --focus: #7bdddb;
    --vul-paper: #4d2634; --vul-rule: #a6506c;
  }
  h2, .big, .rubber-total { color: #ffaec8; }
}
* { box-sizing: border-box; }
:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }
body {
  background: var(--paper); color: var(--ink);
  font-family: Georgia, "Times New Roman", serif;
  font-size: 17px; line-height: 1.45; margin: 0;
}
header {
  background: var(--claret); color: var(--paper);
  padding: 16px 24px; border-bottom: 3px solid #6b0829;
}
.head-inner {
  max-width: 1120px; margin: 0 auto;
  display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 10px;
}
h1 { margin: 0; font-size: clamp(24px, 4vw, 34px); letter-spacing: 0.3px; }
.subtitle { font-size: 15px; opacity: 0.92; }
main { max-width: 1120px; margin: 0 auto; padding: 18px 20px 44px; }
nav.tabs {
  display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px;
  border-bottom: 2px solid var(--rule); padding-bottom: 10px;
}
button {
  background: var(--teal); color: #fff; border: 1.5px solid var(--teal);
  padding: 8px 15px; font: inherit; font-size: 15px; cursor: pointer;
  border-radius: 6px; transition: background 0.14s ease, transform 0.06s ease;
}
button:hover { background: var(--teal-dark); }
button:active { transform: scale(0.98); }
button.tab-btn { background: var(--card); color: var(--ink); border-color: var(--rule); font-weight: 600; }
button.tab-btn.active { background: var(--claret); color: #fff; border-color: var(--claret); }
button.secondary { background: var(--card); color: var(--ink); border-color: var(--rule); }
button.secondary:hover { background: var(--soft); }
button.danger { background: var(--claret); border-color: var(--claret); }
button.danger:hover { background: #770a2f; }
button.pill {
  background: var(--card); color: var(--ink); border: 1.5px solid var(--rule);
  padding: 6px 12px; border-radius: 999px; font-weight: 600; min-width: 42px;
}
button.pill.active { background: var(--teal); color: #fff; border-color: var(--teal); }
button.pill.suit-red { color: var(--red); }
button.pill.suit-red.active { background: var(--red); color: #fff; border-color: var(--red); }
@media screen and (prefers-color-scheme: dark) {
  button.pill.suit-red.active { color: var(--card); }
}
button.sm { padding: 4px 9px; font-size: 13px; }

.card {
  background: var(--card); border: 1px solid var(--rule); border-radius: 10px;
  padding: 20px; margin: 14px 0; box-shadow: 0 2px 8px rgba(51, 48, 46, 0.05);
}
h2 { margin: 0 0 12px; color: var(--claret); font-size: 24px; border-bottom: 1px solid var(--rule); padding-bottom: 6px; }
h3 { margin: 18px 0 8px; color: var(--ink); font-size: 19px; }
.row { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin: 10px 0; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }
label { display: inline-flex; flex-direction: column; gap: 4px; font-size: 14px; color: var(--muted); font-weight: 600; }
input, select, textarea {
  font: inherit; font-size: 16px; padding: 7px 10px; background: var(--input);
  color: var(--ink); border: 1.5px solid var(--input-rule); border-radius: 6px;
}
textarea { width: 100%; min-height: 62px; resize: vertical; }
.pill-group { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.badge {
  display: inline-block; padding: 3px 10px; border-radius: 999px;
  font-size: 13px; font-weight: 700; background: var(--soft); color: var(--ink);
  border: 1px solid var(--rule);
}
.badge.vul { background: var(--vul-paper); color: var(--red); border-color: var(--vul-rule); }
.score-box {
  background: var(--paper); border: 2px solid var(--claret); border-radius: 10px;
  padding: 16px 20px; margin: 14px 0;
}
.big { font-size: clamp(32px, 5vw, 44px); color: var(--claret); font-weight: 700; line-height: 1.15; }
.detail { font-size: 17px; margin-top: 6px; }
.breakdown { font-size: 14px; color: var(--muted); margin-top: 6px; }

table { border-collapse: collapse; width: 100%; margin: 8px 0 14px; font-size: 15px; }
th, td { border: 1px solid var(--rule); padding: 7px 9px; text-align: left; }
th { background: var(--soft); color: var(--ink); font-weight: 700; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.red { color: var(--red); font-weight: 700; }
.black { color: var(--black); font-weight: 700; }
.hidden { display: none !important; }

/* Rubber pad */
.rubber-pad {
  display: grid; grid-template-columns: 1fr 2px 1fr; gap: 0;
  background: var(--pad); border: 2px solid var(--ink); border-radius: 8px;
  max-width: 560px; margin: 14px 0;
}
.rubber-divider { background: var(--ink); }
.rubber-col { padding: 12px 16px; }
.rubber-col h4 { margin: 0 0 8px; text-align: center; font-size: 18px; border-bottom: 1px solid var(--rule); padding-bottom: 4px; }
.rubber-above { min-height: 90px; border-bottom: 3px solid var(--ink); padding-bottom: 8px; margin-bottom: 8px; text-align: right; }
.rubber-below { min-height: 70px; text-align: right; }
.rubber-game { border-top: 2px solid var(--ink); margin-top: 6px; color: var(--muted); font-size: 13px; }
.rubber-total { font-weight: 700; font-size: 20px; color: var(--claret); text-align: right; border-top: 1px dashed var(--rule); padding-top: 6px; margin-top: 6px; }

/* Toast */
#toast {
  position: fixed; right: 20px; bottom: 20px; z-index: 50;
  background: var(--ink); color: var(--paper); padding: 10px 16px;
  border-radius: 8px; font-size: 15px; box-shadow: 0 4px 16px rgba(0,0,0,0.2);
  opacity: 0; pointer-events: none; transition: opacity 0.2s ease;
}
#toast.show { opacity: 1; }

.conv-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
.print-value { display: none; }
#save-error, #save-conflict { padding: 8px 12px; border: 1px solid var(--red); background: var(--card); color: var(--red); }
#save-conflict-message { margin: 0 0 8px; }
.conflict-actions { display: flex; flex-wrap: wrap; gap: 8px; }
@media print {
  header { background: #fff; color: #000; border-bottom: 2px solid #000; padding: 8px 0; }
  nav.tabs, button, .no-print, #toast { display: none !important; }
  body { background: #fff; font-size: 13px; }
  .card { border: 0; box-shadow: none; padding: 4px 0; margin: 0; }
  .conv-grid { grid-template-columns: 1fr 1fr; gap: 8px; }
  .conv-grid label { display: block; }
  .conv-grid textarea { display: none; }
  .print-value { display: block; margin: 4px 0 10px; white-space: pre-wrap; overflow-wrap: anywhere; font-weight: normal; }
}
</style>
</head>
<body>
<header>
  <div class="head-inner">
    <h1>♠ Omarchy Bridge Tools</h1>
    <div class="subtitle">Duplicate Scorer · Club Traveller · Rubber Pad · Hand Evaluator · Convention Card (100% Offline)</div>
  </div>
</header>

<main>
  <nav class="tabs" role="tablist" aria-label="Bridge tools sections">
    <button type="button" class="tab-btn active" id="pick-scorer" role="tab" aria-selected="true" aria-controls="tab-scorer" data-tab="scorer">Duplicate Scorer</button>
    <button type="button" class="tab-btn" id="pick-traveller" role="tab" aria-selected="false" aria-controls="tab-traveller" tabindex="-1" data-tab="traveller">Traveller &amp; Standings</button>
    <button type="button" class="tab-btn" id="pick-rubber" role="tab" aria-selected="false" aria-controls="tab-rubber" tabindex="-1" data-tab="rubber">Rubber Bridge</button>
    <button type="button" class="tab-btn" id="pick-hand" role="tab" aria-selected="false" aria-controls="tab-hand" tabindex="-1" data-tab="hand">Hand Evaluator &amp; Ref</button>
    <button type="button" class="tab-btn" id="pick-card" role="tab" aria-selected="false" aria-controls="tab-card" tabindex="-1" data-tab="card">Convention Card</button>
  </nav>
  <p id="save-error" role="alert" hidden></p>
  <div id="save-conflict" class="no-print" hidden>
    <p id="save-conflict-message" role="alert"></p>
    <div class="conflict-actions">
      <button type="button" id="export-draft-btn" class="secondary">Export draft</button>
      <button type="button" id="reload-latest-btn">Reload latest</button>
      <button type="button" id="overwrite-btn" class="danger">Overwrite anyway</button>
    </div>
  </div>

  <!-- TAB 1: DUPLICATE SCORER -->
  <section id="tab-scorer" class="card" role="tabpanel" aria-labelledby="pick-scorer">
    <h2>Duplicate Bridge Scorer</h2>
    <div class="row">
      <label>Board # (auto Dealer/Vul)
        <input id="s-board" type="number" min="1" max="999" value="1" style="width:92px">
      </label>
      <div id="s-board-meta" class="row" style="margin:0"></div>
      <label style="flex-direction:row;align-items:center;gap:6px;margin-top:16px;color:var(--ink)">
        <input id="s-auto-vul" type="checkbox" checked> Auto-set vulnerability from board
      </label>
    </div>

    <div class="row">
      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:4px">Level</div>
        <div id="level-pills" class="pill-group"></div>
      </div>
      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:4px">Suit / Strain</div>
        <div id="suit-pills" class="pill-group"></div>
      </div>
      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:4px">Declarer</div>
        <div id="decl-pills" class="pill-group"></div>
      </div>
      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:4px">Double</div>
        <div id="dbl-pills" class="pill-group"></div>
      </div>
      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:4px">Declarer Vul</div>
        <div id="vul-pills" class="pill-group"></div>
      </div>
    </div>

    <div class="row">
      <label>Tricks taken (0–13)
        <input id="s-tricks" type="number" min="0" max="13" value="10" style="width:92px">
      </label>
      <div>
        <div style="font-size:13px;color:var(--muted);font-weight:600;margin-bottom:4px">Quick Result</div>
        <div id="res-pills" class="pill-group"></div>
      </div>
      <label>Par / Datum (NS, optional)
        <input id="s-par" type="number" step="10" placeholder="e.g. 420" style="width:120px">
      </label>
    </div>

    <div class="score-box" aria-live="polite">
      <div class="big" id="s-result">+420 to declaring side</div>
      <div class="detail" id="s-detail"></div>
      <div class="breakdown" id="s-breakdown"></div>
    </div>

    <div class="row">
      <label>NS Pair <input id="s-ns" size="8" placeholder="e.g. 1" value="1"></label>
      <label>EW Pair <input id="s-ew" size="8" placeholder="e.g. 2" value="2"></label>
      <label>Opening Lead <input id="s-lead" size="6" placeholder="♠K"></label>
      <button type="button" id="add-trav-btn" style="margin-top:18px">+ Add to Traveller</button>
      <button type="button" id="next-board-btn" class="secondary" style="margin-top:18px">Next Board →</button>
    </div>
  </section>

  <!-- TAB 2: TRAVELLER & STANDINGS -->
  <section id="tab-traveller" class="card hidden" role="tabpanel" aria-labelledby="pick-traveller">
    <h2>Club Traveller &amp; Pair Standings</h2>
    <div class="row no-print">
      <button type="button" id="exp-csv-btn">Export CSV</button>
      <button type="button" id="exp-json-btn" class="secondary">Export JSON</button>
      <button type="button" id="imp-json-btn" class="secondary">Import JSON</button>
      <input type="file" id="imp-file" accept=".json,application/json" class="hidden">
      <button type="button" class="secondary" onclick="window.print()">Print</button>
      <button type="button" id="clear-trav-btn" class="danger">Clear Traveller</button>
    </div>
    <div id="standings-box"></div>
    <div id="boards-box"></div>
  </section>

  <!-- TAB 3: RUBBER BRIDGE -->
  <section id="tab-rubber" class="card hidden" role="tabpanel" aria-labelledby="pick-rubber">
    <h2>Traditional Rubber Bridge Pad</h2>
    <div class="row">
      <label>Side
        <select id="r-side"><option value="we">We</option><option value="they">They</option></select>
      </label>
      <label>Level
        <select id="r-level">
          <option>1</option><option>2</option><option>3</option>
          <option selected>4</option><option>5</option><option>6</option><option>7</option>
        </select>
      </label>
      <label>Suit
        <select id="r-suit">
          <option value="C">♣ Clubs</option><option value="D">♦ Diamonds</option>
          <option value="H" selected>♥ Hearts</option><option value="S">♠ Spades</option><option value="NT">NT</option>
        </select>
      </label>
      <label>Double
        <select id="r-dbl"><option value="0">Undoubled</option><option value="1">Doubled (X)</option><option value="2">Redoubled (XX)</option></select>
      </label>
      <label>Tricks (0–13)
        <input id="r-tricks" type="number" min="0" max="13" value="10" style="width:84px">
      </label>
      <label>Honours
        <select id="r-hon"></select>
      </label>
      <label>Honours recipient
        <select id="r-hon-side"><option value="">Declarer's side (default)</option><option value="we">We</option><option value="they">They</option></select>
      </label>
      <button type="button" id="r-add-btn" style="margin-top:18px">Score Deal</button>
      <button type="button" id="r-new-btn" class="secondary" style="margin-top:18px">New Rubber</button>
    </div>
    <div id="rubber-status" class="detail"></div>
    <div class="rubber-pad">
      <div class="rubber-col">
        <h4>WE <span id="r-we-vul" class="badge">NV</span></h4>
        <div class="rubber-above" id="r-we-above"></div>
        <div class="rubber-below" id="r-we-below"></div>
        <div class="rubber-total" id="r-we-total">0</div>
      </div>
      <div class="rubber-divider"></div>
      <div class="rubber-col">
        <h4>THEY <span id="r-they-vul" class="badge">NV</span></h4>
        <div class="rubber-above" id="r-they-above"></div>
        <div class="rubber-below" id="r-they-below"></div>
        <div class="rubber-total" id="r-they-total">0</div>
      </div>
    </div>
    <div id="rubber-log"></div>
  </section>

  <!-- TAB 4: HAND EVALUATOR & QUICK REFERENCE -->
  <section id="tab-hand" class="card hidden" role="tabpanel" aria-labelledby="pick-hand">
    <h2>Hand Evaluator &amp; Quick Reference</h2>
    <div class="grid-2">
      <div>
        <h3>Hand Evaluator (HCP · Shape · LTC)</h3>
        <p style="font-size:14px;color:var(--muted);margin-top:0">Enter cards per suit (e.g. <code>AKJ4</code>, <code>Q92</code>, <code>T85</code>, <code>763</code>).</p>
        <div class="row">
          <label><span class="black">♠ Spades</span><input id="h-s" value="AKJ4" size="12"></label>
          <label><span class="red">♥ Hearts</span><input id="h-h" value="Q92" size="12"></label>
          <label><span class="red">♦ Diamonds</span><input id="h-d" value="T85" size="12"></label>
          <label><span class="black">♣ Clubs</span><input id="h-c" value="K73" size="12"></label>
          <label>System
            <select id="h-sys"><option value="Acol">Acol (Weak NT, 4-card majors)</option><option value="SAYC">SAYC (Strong NT, 5-card majors)</option></select>
          </label>
        </div>
        <div class="score-box" id="h-out" aria-live="polite"></div>
        <p>Opening suggestions are guidelines, not bidding rules. Follow your partnership agreements.</p>
      </div>
      <div>
        <h3>Duplicate Scoring Quick Cheat Sheet</h3>
        <table>
          <tr><th>Contract</th><th class="num">NV</th><th class="num">Vul</th></tr>
          <tr><td>Partscore bonus (trick score &lt; 100)</td><td class="num">+50</td><td class="num">+50</td></tr>
          <tr><td>Game bonus (contract trick score ≥ 100; a double or redouble can turn a partscore into game)</td><td class="num">+300</td><td class="num">+500</td></tr>
          <tr><td>Small slam (6-level)</td><td class="num">+500</td><td class="num">+750</td></tr>
          <tr><td>Grand slam (7-level)</td><td class="num">+1000</td><td class="num">+1500</td></tr>
          <tr><td>Undertricks (undoubled)</td><td class="num">-50 each</td><td class="num">-100 each</td></tr>
          <tr><td>Undertricks (doubled: 1 / 2 / 3 / 4 total, then each additional)</td><td class="num">−100 / −300 / −500 / −800; then −300 each</td><td class="num">−200 / −500 / −800 / −1100; then −300 each</td></tr>
          <tr><td>Doubled / Redoubled insult (making)</td><td class="num">+50 / +100</td><td class="num">+50 / +100</td></tr>
          <tr><td>Overtricks (X / XX)</td><td class="num">+100 / +200</td><td class="num">+200 / +400</td></tr>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 5: CONVENTION CARD -->
  <section id="tab-card" class="card hidden" role="tabpanel" aria-labelledby="pick-card">
    <h2>Partnership Convention Card</h2>
    <div class="row no-print">
      <label>Load System Preset
        <select id="preset-select"></select>
      </label>
      <button type="button" id="apply-preset-btn" class="secondary" style="margin-top:18px">Apply Preset</button>
      <button type="button" id="save-card-btn" style="margin-top:18px">Save Card</button>
      <button type="button" class="secondary" style="margin-top:18px" onclick="window.print()">Print Card</button>
      <button type="button" id="exp-card-btn" class="secondary" style="margin-top:18px">Export Text</button>
    </div>
    <div id="conv-grid" class="conv-grid"></div>
  </section>
</main>

<div id="toast" role="status" aria-live="polite"></div>

<script>
(function () {
  "use strict";
  const DEALERS = ["N", "E", "S", "W"];
  const VUL_CYCLE = [
    "None","NS","EW","Both","NS","EW","Both","None",
    "EW","Both","None","NS","Both","None","NS","EW"
  ];
  const IMP_BOUNDS = [20,50,90,130,170,220,270,320,370,430,500,600,750,900,1100,1300,1500,1750,2000,2250,2500,3000,3500,4000];
  const SUIT_SYM = { C: "♣", D: "♦", H: "♥", S: "♠", NT: "NT" };
  const CONV_LABELS = {
    partnership: "Partnership",
    system: "General System",
    ntRange: "1NT Range & Style",
    majors: "Major Openings",
    openings: "Opening Bids (1- & 2-Level)",
    responses: "Responses & Raises",
    overcalls: "Competitive & Overcalls",
    doubles: "Doubles",
    slam: "Slam Bidding",
    carding: "Leads & Carding",
    notes: "Partnership Notes"
  };

  let PRESETS = {};
  let state = { boards: [], rubber: null, convention: {} };
  let dataRevision = 0;
  let conflictRevision = null;
  let reloadingLatest = false;
  let scorer = { level: 4, suit: "H", decl: "S", dbl: 0, vul: false };
  let saveQueue = Promise.resolve();
  const $ = (id) => document.getElementById(id);

  function toast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), 2200);
  }

  function boardMeta(bnum) {
    const n = Math.max(1, parseInt(bnum, 10) || 1);
    const dealer = DEALERS[(n - 1) % 4];
    const vul = VUL_CYCLE[(n - 1) % 16];
    return { board: n, dealer, vul, nsVul: vul === "NS" || vul === "Both", ewVul: vul === "EW" || vul === "Both" };
  }

  function scoreBreakdown(level, suit, dbl, vul, tricks) {
    if (level === 0) {
      return { total: 0, text: "Passed out (0)", res: 0 };
    }
    const t = Math.max(0, Math.min(13, parseInt(tricks, 10) || 0));
    const res = t - (6 + level);
    if (res < 0) {
      const u = -res;
      let pen;
      if (dbl === 0) pen = u * (vul ? 100 : 50);
      else if (vul) pen = (200 + (u - 1) * 300) * (dbl === 2 ? 2 : 1);
      else {
        const basePen = u === 1 ? 100 : u === 2 ? 300 : u === 3 ? 500 : 500 + (u - 3) * 300;
        pen = basePen * (dbl === 2 ? 2 : 1);
      }
      return { total: -pen, text: `Undertricks (${u} down): -${pen}`, res };
    }
    const base = suit === "NT" ? 40 + 30 * (level - 1) : ({ C: 20, D: 20, H: 30, S: 30 }[suit] * level);
    const trick = base * [1, 2, 4][dbl];
    const gameOrPart = trick >= 100 ? (vul ? 500 : 300) : 50;
    const slam = level === 6 ? (vul ? 750 : 500) : level === 7 ? (vul ? 1500 : 1000) : 0;
    const insult = dbl === 1 ? 50 : dbl === 2 ? 100 : 0;
    let over = 0;
    if (res > 0) {
      if (dbl === 0) over = res * (suit === "H" || suit === "S" || suit === "NT" ? 30 : 20);
      else if (dbl === 1) over = res * (vul ? 200 : 100);
      else over = res * (vul ? 400 : 200);
    }
    const total = trick + gameOrPart + slam + insult + over;
    const parts = [`Trick ${trick}`, (trick >= 100 ? "Game" : "Partscore") + ` +${gameOrPart}`];
    if (slam) parts.push(`Slam +${slam}`);
    if (insult) parts.push(`Insult +${insult}`);
    if (over) parts.push(`Overtricks +${over}`);
    return { total, text: parts.join(" · "), res, trick, slam, insult, over };
  }

  function calcImps(diff) {
    if (!diff) return 0;
    const d = Math.abs(diff);
    return Math.sign(diff) * IMP_BOUNDS.filter((b) => d >= b).length;
  }

  function butlerDatum(scores) {
    if (!scores.length) return 0;
    const sorted = scores.slice().sort((a, b) => a - b);
    const trimmed = sorted.length >= 5 ? sorted.slice(1, -1) : sorted;
    const sum = trimmed.reduce((a, b) => a + b, 0);
    return Math.sign(sum) * Math.floor((Math.abs(sum) + 5 * trimmed.length) / (10 * trimmed.length)) * 10 || 0;
  }

  function formatContract(level, suit, dbl, res) {
    if (level === 0) return "Pass";
    const dblStr = dbl === 1 ? "X" : dbl === 2 ? "XX" : "";
    const resStr = res === 0 ? "=" : res > 0 ? `+${res}` : `${res}`;
    return `${level}${SUIT_SYM[suit] || suit}${dblStr} ${resStr}`;
  }

  const tabs = Array.from(document.querySelectorAll(".tab-btn"));
  function selectTab(tab) {
    tabs.forEach((item) => {
      const selected = item === tab;
      item.classList.toggle("active", selected);
      item.setAttribute("aria-selected", String(selected));
      item.tabIndex = selected ? 0 : -1;
      $("tab-" + item.dataset.tab).classList.toggle("hidden", !selected);
    });
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (e) => {
      let next;
      if (e.key === "ArrowLeft") next = (index + tabs.length - 1) % tabs.length;
      else if (e.key === "ArrowRight") next = (index + 1) % tabs.length;
      else if (e.key === "Home") next = 0;
      else if (e.key === "End") next = tabs.length - 1;
      else return;
      e.preventDefault();
      selectTab(tabs[next]);
      tabs[next].focus();
    });
  });

  // Build scorer pill controls safely via DOM
  function buildScorerPills() {
    const levels = [{ v: 0, label: "Pass" }, 1, 2, 3, 4, 5, 6, 7];
    levels.forEach((item) => {
      const val = typeof item === "object" ? item.v : item;
      const lbl = typeof item === "object" ? item.label : String(item);
      const b = document.createElement("button");
      b.type = "button"; b.className = "pill"; b.textContent = lbl; b.dataset.v = String(val);
      b.addEventListener("click", () => {
        scorer.level = val;
        if (val > 0) $("s-tricks").value = String(6 + val);
        refreshScorer();
      });
      $("level-pills").appendChild(b);
    });

    [["C", "♣"], ["D", "♦"], ["H", "♥"], ["S", "♠"], ["NT", "NT"]].forEach(([code, sym]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "pill" + (code === "H" || code === "D" ? " suit-red" : "");
      b.textContent = sym; b.dataset.v = code;
      b.addEventListener("click", () => { scorer.suit = code; refreshScorer(); });
      $("suit-pills").appendChild(b);
    });

    ["N", "S", "E", "W"].forEach((d) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "pill"; b.textContent = d; b.dataset.v = d;
      b.addEventListener("click", () => { scorer.decl = d; syncAutoVul(); refreshScorer(); });
      $("decl-pills").appendChild(b);
    });

    [[0, "None"], [1, "X"], [2, "XX"]].forEach(([v, lbl]) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "pill"; b.textContent = lbl; b.dataset.v = String(v);
      b.addEventListener("click", () => { scorer.dbl = v; refreshScorer(); });
      $("dbl-pills").appendChild(b);
    });

    [[false, "NV"], [true, "Vul"]].forEach(([v, lbl]) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "pill"; b.textContent = lbl; b.dataset.v = String(v);
      b.addEventListener("click", () => {
        $("s-auto-vul").checked = false;
        scorer.vul = v;
        refreshScorer();
      });
      $("vul-pills").appendChild(b);
    });

    [-4, -3, -2, -1, 0, 1, 2, 3].forEach((r) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "pill sm";
      b.textContent = r === 0 ? "=" : r > 0 ? `+${r}` : String(r);
      b.dataset.r = String(r);
      b.addEventListener("click", () => {
        if (scorer.level === 0) return;
        const t = Math.max(0, Math.min(13, 6 + scorer.level + r));
        $("s-tricks").value = String(t);
        refreshScorer();
      });
      $("res-pills").appendChild(b);
    });
  }

  function syncAutoVul() {
    const meta = boardMeta($("s-board").value);
    const metaBox = $("s-board-meta");
    metaBox.textContent = "";
    const dBadge = document.createElement("span");
    dBadge.className = "badge";
    dBadge.textContent = `Dealer: ${meta.dealer}`;
    const vBadge = document.createElement("span");
    vBadge.className = "badge" + (meta.vul !== "None" ? " vul" : "");
    vBadge.textContent = `Vul: ${meta.vul}`;
    metaBox.append(dBadge, vBadge);
    if ($("s-auto-vul").checked) {
      scorer.vul = (scorer.decl === "N" || scorer.decl === "S") ? meta.nsVul : meta.ewVul;
    }
  }

  function refreshScorer() {
    syncAutoVul();
    let tricks = parseInt($("s-tricks").value, 10);
    if (isNaN(tricks)) tricks = scorer.level > 0 ? 6 + scorer.level : 0;
    tricks = Math.max(0, Math.min(13, tricks));
    $("s-tricks").value = String(tricks);

    document.querySelectorAll("#level-pills button").forEach((b) => b.classList.toggle("active", Number(b.dataset.v) === scorer.level));
    document.querySelectorAll("#suit-pills button").forEach((b) => b.classList.toggle("active", b.dataset.v === scorer.suit));
    document.querySelectorAll("#decl-pills button").forEach((b) => b.classList.toggle("active", b.dataset.v === scorer.decl));
    document.querySelectorAll("#dbl-pills button").forEach((b) => b.classList.toggle("active", Number(b.dataset.v) === scorer.dbl));
    document.querySelectorAll("#vul-pills button").forEach((b) => b.classList.toggle("active", (b.dataset.v === "true") === scorer.vul));

    const bd = scoreBreakdown(scorer.level, scorer.suit, scorer.dbl, scorer.vul, tricks);
    document.querySelectorAll("#res-pills button").forEach((b) => b.classList.toggle("active", scorer.level > 0 && Number(b.dataset.r) === bd.res));

    const ns = scorer.level === 0 ? 0 : (scorer.decl === "N" || scorer.decl === "S" ? bd.total : -bd.total);
    const sign = (n) => (n >= 0 ? `+${n}` : `${n}`);
    $("s-result").textContent = scorer.level === 0 ? "0 (Passed Out)" : `${sign(bd.total)} to declaring side`;

    const parRaw = $("s-par").value.trim();
    const parNote = parRaw !== "" && !isNaN(Number(parRaw))
      ? ` · vs par ${sign(calcImps(ns - Number(parRaw)))} IMPs (NS)`
      : "";
    $("s-detail").textContent =
      (scorer.level === 0 ? "Passed out" : `${formatContract(scorer.level, scorer.suit, scorer.dbl, bd.res)} by ${scorer.decl} (${scorer.vul ? "Vul" : "NV"})`)
      + ` · NS ${sign(ns)} / EW ${sign(-ns)}${parNote}`;
    $("s-breakdown").textContent = bd.text;

    return {
      board: Math.max(1, parseInt($("s-board").value, 10) || 1),
      nsPair: $("s-ns").value.trim(),
      ewPair: $("s-ew").value.trim(),
      lead: $("s-lead").value.trim(),
      level: scorer.level,
      suit: scorer.suit,
      dbl: scorer.dbl,
      vul: scorer.vul,
      tricks,
      result: bd.res,
      declarer: scorer.level === 0 ? "-" : scorer.decl,
      score: bd.total,
      ns
    };
  }

  $("s-board").addEventListener("input", refreshScorer);
  $("s-auto-vul").addEventListener("change", refreshScorer);
  $("s-tricks").addEventListener("input", refreshScorer);
  $("s-par").addEventListener("input", refreshScorer);

  $("add-trav-btn").addEventListener("click", async () => {
    const entry = refreshScorer();
    const existing = state.boards.filter((row) => (row.board ?? 1) === entry.board);
    const duplicates = repeatedPairs([...existing, entry]);
    if (duplicates.includes(entry.nsPair) || duplicates.includes(entry.ewPair)) {
      toast("Each pair can appear only once per board (in either direction).");
      return;
    }
    state.boards.push(entry);
    renderTraveller();
    await saveData("Added Board " + entry.board + " to traveller");
  });

  $("next-board-btn").addEventListener("click", () => {
    $("s-board").value = String((parseInt($("s-board").value, 10) || 1) + 1);
    $("s-lead").value = "";
    refreshScorer();
  });

  // Safe DOM table helper (zero XSS)
  function cell(tag, text, cls) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.textContent = text;
    return el;
  }

  function travellerPairId(pair) {
    return pair?.trim() ?? "";
  }

  function repeatedPairs(rows) {
    const seen = new Set();
    const duplicates = new Set();
    rows.forEach((row) => {
      [row.nsPair, row.ewPair].forEach((pair) => {
        const id = travellerPairId(pair);
        if (!id) return;
        if (seen.has(id)) duplicates.add(id);
        seen.add(id);
      });
    });
    return [...duplicates];
  }

  function renderTraveller() {
    const sBox = $("standings-box");
    const bBox = $("boards-box");
    sBox.textContent = "";
    bBox.textContent = "";

    if (!state.boards.length) {
      const p = document.createElement("p");
      p.textContent = "No boards recorded yet. Score a contract on the Duplicate Scorer tab and click '+ Add to Traveller'.";
      bBox.appendChild(p);
      return;
    }

    const byBoard = new Map();
    state.boards.forEach((row) => {
      const bn = Number(row.board) || 1;
      if (!byBoard.has(bn)) byBoard.set(bn, []);
      byBoard.get(bn).push(row);
    });

    const pairStats = new Map();
    const ensurePair = (name) => {
      if (!pairStats.has(name)) pairStats.set(name, { pair: name, boards: 0, mp: 0, maxMp: 0, butler: 0 });
      return pairStats.get(name);
    };

    const sortedBoards = Array.from(byBoard.keys()).sort((a, b) => a - b);
    sortedBoards.forEach((bn) => {
      const items = byBoard.get(bn);
      const nsScores = items.map((row) => Number(row.ns) || 0);
      const datum = butlerDatum(nsScores);
      const top = 2 * Math.max(0, items.length - 1);
      const meta = boardMeta(bn);

      const h3 = document.createElement("h3");
      h3.textContent = `Board ${bn}  (Dealer ${meta.dealer} · Vul ${meta.vul}${items.length > 1 ? ` · Butler datum ${datum >= 0 ? "+" : ""}${datum}` : ""})`;
      bBox.appendChild(h3);
      const duplicates = repeatedPairs(items);
      if (duplicates.length) {
        bBox.appendChild(cell("p", "Repeated pair IDs on this board (included in scores): " + duplicates.join(", "), "red"));
      }

      const tbl = document.createElement("table");
      const hdr = document.createElement("tr");
      ["NS Pair", "EW Pair", "Contract", "By", "Lead", "NS Score", "EW Score", "NS MP", "NS %", "NS Butler", ""].forEach((t, i) => {
        hdr.appendChild(cell("th", t, i >= 5 && i <= 9 ? "num" : ""));
      });
      tbl.appendChild(hdr);

      items.forEach((row, i) => {
        const s = Number(row.ns) || 0;
        let mp = 0;
        nsScores.forEach((o, j) => { if (j !== i) mp += (s > o ? 2 : s === o ? 1 : 0); });
        const pct = top > 0 ? ((100 * mp) / top).toFixed(1) + "%" : "—";
        const bImp = items.length > 1 ? calcImps(s - datum) : 0;

        const nsPair = travellerPairId(row.nsPair);
        const ewPair = travellerPairId(row.ewPair);
        if (nsPair) {
          const st = ensurePair(nsPair);
          st.boards += 1; st.mp += mp; st.maxMp += top; st.butler += bImp;
        }
        if (ewPair) {
          const st = ensurePair(ewPair);
          st.boards += 1; st.mp += (top - mp); st.maxMp += top; st.butler -= bImp;
        }

        const tr = document.createElement("tr");
        tr.appendChild(cell("td", nsPair || "NS"));
        tr.appendChild(cell("td", ewPair || "EW"));
        const res = typeof row.result === "number" ? row.result : (Number(row.tricks) - (6 + Number(row.level)));
        const cTd = cell("td", formatContract(Number(row.level), row.suit, Number(row.dbl) || 0, res),
          row.suit === "H" || row.suit === "D" ? "red" : "black");
        tr.appendChild(cTd);
        tr.appendChild(cell("td", String(row.declarer || "")));
        tr.appendChild(cell("td", String(row.lead || "")));
        tr.appendChild(cell("td", s > 0 ? `+${s}` : String(s), "num"));
        tr.appendChild(cell("td", -s > 0 ? `+${-s}` : String(-s), "num"));
        tr.appendChild(cell("td", top === 0 ? "—" : String(mp), "num"));
        tr.appendChild(cell("td", pct, "num"));
        tr.appendChild(cell("td", top === 0 ? "—" : bImp > 0 ? `+${bImp}` : String(bImp), "num"));

        const actTd = document.createElement("td");
        actTd.className = "no-print";
        const delBtn = document.createElement("button");
        delBtn.type = "button"; delBtn.className = "secondary sm"; delBtn.textContent = "✕";
        delBtn.title = "Delete this row";
        delBtn.addEventListener("click", async () => {
          const idx = state.boards.indexOf(row);
          if (idx < 0) return;
          state.boards.splice(idx, 1);
          delete state.traveller;
          renderTraveller();
          await saveData("Deleted board entry");
        });
        actTd.appendChild(delBtn);
        tr.appendChild(actTd);
        tbl.appendChild(tr);
      });
      bBox.appendChild(tbl);
    });

    // Ranked pair leaderboard
    const ranked = Array.from(pairStats.values()).map((st) => ({
      ...st,
      pct: st.maxMp > 0 ? (100 * st.mp) / st.maxMp : null
    })).sort((a, b) => (b.pct ?? -1) - (a.pct ?? -1) || b.mp - a.mp || a.pair.localeCompare(b.pair));

    if (ranked.length) {
      const h3 = document.createElement("h3");
      h3.textContent = "Pair Standings (Ranked by Matchpoint %)";
      sBox.appendChild(h3);
      const tbl = document.createElement("table");
      const hdr = document.createElement("tr");
      ["Rank", "Pair", "Boards", "MP", "Max MP", "Matchpoint %", "Butler IMPs"].forEach((t, i) => {
        hdr.appendChild(cell("th", t, i >= 2 ? "num" : ""));
      });
      tbl.appendChild(hdr);
      ranked.forEach((r, idx) => {
        const tr = document.createElement("tr");
        tr.appendChild(cell("td", r.pct === null ? "—" : String(idx + 1)));
        tr.appendChild(cell("td", r.pair));
        tr.appendChild(cell("td", String(r.boards), "num"));
        tr.appendChild(cell("td", String(r.mp), "num"));
        tr.appendChild(cell("td", String(r.maxMp), "num"));
        tr.appendChild(cell("td", r.pct === null ? "—" : r.pct.toFixed(1) + "%", "num"));
        tr.appendChild(cell("td", r.butler > 0 ? `+${r.butler}` : String(r.butler), "num"));
        tbl.appendChild(tr);
      });
      sBox.appendChild(tbl);
    }
  }

  // Rubber Bridge
  function newRubber() {
    return { weGames: 0, theyGames: 0, weBelow: 0, theyBelow: 0, weAbove: 0, theyAbove: 0, history: [], finished: false };
  }

  function ensureRubber() {
    return state.rubber ??= newRubber();
  }

  function rubberOutcome(weTotal, theyTotal) {
    return weTotal === theyTotal ? "Tie" : `${weTotal > theyTotal ? "We" : "They"} win by ${Math.abs(weTotal - theyTotal)}`;
  }

  function rubberDealScore(level, suit, dbl, vul, tricks, honours, honoursForDefenders) {
    const contract = scoreBreakdown(level, suit, dbl, vul, tricks);
    const declaringHonours = honoursForDefenders ? 0 : honours;
    const defendingHonours = honoursForDefenders ? honours : 0;
    const { res } = contract;
    if (res < 0) return { below: 0, above: declaringHonours, opponent_above: defendingHonours - contract.total, result: res };
    return { below: contract.trick, above: declaringHonours + contract.slam + contract.insult + contract.over,
      opponent_above: defendingHonours, result: res };
  }

  function rubberBelowLines(history) {
    const lines = { we: [], they: [] };
    let we = 0, they = 0, game = 0;
    history.forEach((deal) => {
      if (deal.weBelow > 0) {
        lines.we.push({ text: `+${deal.weBelow} (${deal.note})` });
        we += deal.weBelow;
      }
      if (deal.theyBelow > 0) {
        lines.they.push({ text: `+${deal.theyBelow} (${deal.note})` });
        they += deal.theyBelow;
      }
      if (we >= 100 || they >= 100) {
        const divider = { text: `Game ${++game} · ${we >= 100 ? "We" : "They"}`, cls: "rubber-game" };
        lines.we.push(divider);
        lines.they.push(divider);
        we = 0;
        they = 0;
      }
    });
    return lines;
  }

  function renderRubber() {
    const rb = ensureRubber();
    $("r-we-vul").textContent = rb.weGames >= 1 ? "VUL (1 game)" : "NV";
    $("r-we-vul").className = "badge" + (rb.weGames >= 1 ? " vul" : "");
    $("r-they-vul").textContent = rb.theyGames >= 1 ? "VUL (1 game)" : "NV";
    $("r-they-vul").className = "badge" + (rb.theyGames >= 1 ? " vul" : "");

    const fillLines = (el, items) => {
      el.textContent = "";
      if (!items.length) { el.textContent = "—"; return; }
      items.forEach(({ text, cls }) => el.appendChild(cell("div", text, cls)));
    };

    const below = rubberBelowLines(rb.history);
    fillLines($("r-we-above"), rb.history.filter((h) => h.weAbove > 0).map((h) => ({ text: `+${h.weAbove} (${h.note})` })));
    fillLines($("r-they-above"), rb.history.filter((h) => h.theyAbove > 0).map((h) => ({ text: `+${h.theyAbove} (${h.note})` })));
    fillLines($("r-we-below"), below.we);
    fillLines($("r-they-below"), below.they);

    const weTot = rb.weAbove + rb.weBelow;
    const theyTot = rb.theyAbove + rb.theyBelow;
    $("r-we-total").textContent = String(weTot);
    $("r-they-total").textContent = String(theyTot);
    $("rubber-status").textContent = rb.finished
      ? `Rubber complete! Final: We ${weTot} — They ${theyTot} (${rubberOutcome(weTot, theyTot)}). Click 'New Rubber' to start another.`
      : `Games: We ${rb.weGames} — They ${rb.theyGames} · Current partscore below: We ${rb.weBelow} / They ${rb.theyBelow}`;
  }

  function syncRubberHonoursOptions() {
    const strain = $("r-suit").value === "NT" ? "nt" : "trump";
    const options = [[0, "None (0)"]];
    if (strain === "nt") options.push([150, "4 aces in one hand (150)"]);
    else options.push([100, "4 trump honours in one hand (100)"], [150, "5 trump honours in one hand (150)"]);
    const select = $("r-hon");
    const previous = select.dataset.strain === strain ? select.value : "0";
    select.replaceChildren(...options.map(([points, label]) => new Option(label, String(points))));
    select.value = previous;
    select.dataset.strain = strain;
  }

  function resetRubberHonours() {
    $("r-hon").value = "0";
    $("r-hon-side").value = "";
  }

  $("r-suit").addEventListener("change", syncRubberHonoursOptions);

  $("r-add-btn").addEventListener("click", async () => {
    const rb = ensureRubber();
    if (rb.finished) { toast("Rubber is finished — click New Rubber"); return; }
    const side = $("r-side").value;
    const level = Number($("r-level").value);
    const suit = $("r-suit").value;
    const dbl = Number($("r-dbl").value);
    const tricks = Math.max(0, Math.min(13, parseInt($("r-tricks").value, 10) || 0));
    const hon = Number($("r-hon").value);
    const vul = side === "we" ? rb.weGames >= 1 : rb.theyGames >= 1;
    const recipient = $("r-hon-side").value || side;
    const score = rubberDealScore(level, suit, dbl, vul, tricks, hon, recipient !== side);
    const note = formatContract(level, suit, dbl, score.result);
    const weAbove = side === "we" ? score.above : score.opponent_above;
    const theyAbove = side === "we" ? score.opponent_above : score.above;
    const weBelow = side === "we" ? score.below : 0;
    const theyBelow = side === "they" ? score.below : 0;

    rb.weAbove += weAbove; rb.weBelow += weBelow;
    rb.theyAbove += theyAbove; rb.theyBelow += theyBelow;
    rb.history.push({ note, weAbove, weBelow, theyAbove, theyBelow });

    // Check game & rubber completion
    if (rb.weBelow >= 100) {
      rb.weGames += 1;
      rb.weAbove += rb.weBelow; rb.theyAbove += rb.theyBelow;
      rb.weBelow = 0; rb.theyBelow = 0;
      if (rb.weGames >= 2) {
        const bonus = rb.theyGames === 0 ? 700 : 500;
        rb.weAbove += bonus;
        rb.history.push({ note: `Rubber bonus (${rb.theyGames === 0 ? "2-0" : "2-1"})`, weAbove: bonus, weBelow: 0, theyAbove: 0, theyBelow: 0 });
        rb.finished = true;
      }
    } else if (rb.theyBelow >= 100) {
      rb.theyGames += 1;
      rb.weAbove += rb.weBelow; rb.theyAbove += rb.theyBelow;
      rb.weBelow = 0; rb.theyBelow = 0;
      if (rb.theyGames >= 2) {
        const bonus = rb.weGames === 0 ? 700 : 500;
        rb.theyAbove += bonus;
        rb.history.push({ note: `Rubber bonus (${rb.weGames === 0 ? "2-0" : "2-1"})`, weAbove: 0, weBelow: 0, theyAbove: bonus, theyBelow: 0 });
        rb.finished = true;
      }
    }
    resetRubberHonours();
    renderRubber();
    await saveData("Rubber deal scored");
  });

  $("r-new-btn").addEventListener("click", async () => {
    state.rubber = newRubber();
    resetRubberHonours();
    renderRubber();
    await saveData("Started new rubber");
  });

  // Hand Evaluator
  function evaluateHand(spades, hearts, diamonds, clubs, system = "Acol") {
    const suits = [spades, hearts, diamonds, clubs].map((raw, i) => {
      const suit = "SHDC"[i];
      const ranks = (raw || "").trim().toUpperCase().replace(/10/g, "T");
      if (!/^[AKQJT98765432]*$/.test(ranks)) throw new Error(`Invalid card in ${suit} suit: use AKQJT98765432 or 10.`);
      if (new Set(ranks).size !== ranks.length) throw new Error(`Duplicate card in ${suit} suit.`);
      return ranks;
    });
    const lens = suits.map((s) => s.length);
    const total = lens.reduce((a, b) => a + b, 0);
    if (total !== 13) throw new Error(`A hand must contain exactly 13 cards (got ${total}).`);
    const hcpMap = { A: 4, K: 3, Q: 2, J: 1 };
    let hcp = 0, lenPts = 0, shortPts = 0, ltc = 0;
    suits.forEach((s) => {
      for (const c of s) hcp += hcpMap[c] || 0;
      lenPts += Math.max(0, s.length - 4);
      shortPts += s.length === 0 ? 3 : s.length === 1 ? 2 : s.length === 2 ? 1 : 0;
      const top = Math.min(3, s.length);
      let l = top;
      if (s.includes("A")) l -= 1;
      if (s.includes("K") && s.length >= 2) l -= 1;
      if (s.includes("Q") && s.length >= 3) l -= 1;
      ltc += Math.max(0, l);
    });
    const sorted = lens.slice().sort((a, b) => b - a).join("");
    const bal = ["4333", "4432", "5332"].includes(sorted);
    const isAcol = (system || "Acol").toLowerCase().includes("acol");
    const [sl, hl, dl, cl] = lens;
    let sug = "Pass";
    if (hcp >= 23 || (hcp === 22 && (!isAcol || !bal))) sug = "2C (Strong artificial / game-forcing)";
    else if (bal && hcp >= 20 && hcp <= 22) sug = isAcol ? "2NT (20–22 balanced)" : "2NT (20–21 balanced)";
    else if (isAcol && bal && hcp >= 12 && hcp <= 14) sug = "1NT (Acol 12–14 weak NT)";
    else if (!isAcol && bal && hcp >= 15 && hcp <= 17) sug = "1NT (SAYC 15–17 strong NT)";
    else if (hcp >= 12 || (hcp + lenPts >= 13 && hcp >= 10)) {
      const m = isAcol ? 4 : 5;
      if (sl >= m && sl >= hl && sl >= dl && sl >= cl) sug = "1S";
      else if (hl >= m && hl >= dl && hl >= cl) sug = "1H";
      else if (dl > cl || (dl === cl && dl >= 4)) sug = "1D";
      else sug = "1C";
    } else if (hcp >= 6 && hcp <= 10) {
      if (sl >= 7) sug = "3S (Pre-empt)";
      else if (hl >= 7) sug = "3H (Pre-empt)";
      else if (dl >= 7) sug = "3D (Pre-empt)";
      else if (cl >= 7) sug = "3C (Pre-empt)";
      else if (sl === 6) sug = "2S (Weak Two)";
      else if (hl === 6) sug = "2H (Weak Two)";
      else if (dl === 6) sug = "2D (Weak Two)";
    }

    return { cards: total, hcp, length_points: lenPts, total_points_length: hcp + lenPts,
      shortage_points: shortPts, ltc, shape: lens.join("-"), balanced: bal, suggestion: sug };
  }

  function evalHandUI() {
    const out = $("h-out");
    out.textContent = "";
    try {
      const result = evaluateHand(...["h-s", "h-h", "h-d", "h-c", "h-sys"].map((id) => $(id).value));
      const bid = result.suggestion.replace(/^([1-7])([CDHS])/, (_, level, suit) => level + SUIT_SYM[suit]);
      out.append(
        cell("div", `${result.hcp} HCP · ${bid}`, "big"),
        cell("div", `Shape: ${result.shape} (${result.balanced ? "Balanced" : "Unbalanced"}) · Cards: ${result.cards}`, "detail"),
        cell("div", `Length points: +${result.length_points} (Total ${result.total_points_length}) · Shortage points: +${result.shortage_points} · Losing Trick Count (LTC): ${result.ltc}`, "breakdown")
      );
    } catch (error) {
      out.appendChild(cell("div", error.message, "red"));
    }
  }
  ["h-s", "h-h", "h-d", "h-c", "h-sys"].forEach((id) => $(id).addEventListener("input", evalHandUI));

  // Convention Card (XSS-safe DOM rendering + System Presets)
  function renderConv() {
    const grid = $("conv-grid");
    grid.textContent = "";
    Object.keys(CONV_LABELS).forEach((k) => {
      const wrap = document.createElement("label");
      wrap.textContent = CONV_LABELS[k];
      const ta = document.createElement("textarea");
      ta.value = state.convention[k] || "";
      const printField = cell("div", ta.value, "print-value");
      ta.addEventListener("input", () => {
        state.convention[k] = ta.value;
        printField.textContent = ta.value;
      });
      wrap.append(ta, printField);
      grid.appendChild(wrap);
    });
  }

  $("apply-preset-btn").addEventListener("click", async () => {
    const name = $("preset-select").value;
    if (PRESETS[name]) {
      const partnership = state.convention.partnership;
      state.convention = { ...PRESETS[name], ...(partnership?.trim() ? { partnership } : {}) };
      renderConv();
      await saveData("Applied " + name + " preset");
    }
  });
  $("save-card-btn").addEventListener("click", () => saveData("Convention card saved locally"));

  // CSV / JSON Export & Import
  function csvCell(v) {
    const text = String(v ?? "");
    const s = typeof v === "string" && /^[ \n]*[=+@\t\r-]/.test(text) ? "'" + text : text;
    return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function travellerCsv(boards) {
    const rows = [["board","dealer","vul","nsPair","ewPair","contract","declarer","lead","nsScore","ewScore","notes"]];
    boards.forEach((b) => {
      const meta = boardMeta(b.board);
      const res = typeof b.result === "number" ? b.result : (Number(b.tricks) - (6 + Number(b.level)));
      rows.push([
        b.board, meta.dealer, meta.vul, b.nsPair, b.ewPair,
        formatContract(Number(b.level), b.suit, Number(b.dbl) || 0, res),
        b.declarer, b.lead || "", b.ns ?? 0, -(b.ns ?? 0), typeof b.notes === "string" ? b.notes : ""
      ]);
    });
    return rows.map((row) => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
  }

  function download(name, text, mime) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: mime || "text/plain;charset=utf-8" }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  $("exp-csv-btn").addEventListener("click", () => {
    download("bridge-traveller.csv", travellerCsv(state.boards), "text/csv;charset=utf-8");
  });

  $("exp-json-btn").addEventListener("click", () => {
    download("bridge-tools-backup.json", JSON.stringify(state, null, 2) + "\n", "application/json");
  });

  $("export-draft-btn").addEventListener("click", () => {
    download("bridge-tools-draft.json", JSON.stringify(state, null, 2) + "\n", "application/json");
  });

  $("imp-json-btn").addEventListener("click", () => $("imp-file").click());

  function flattenTraveller(traveller) {
    return Object.entries(traveller).flatMap(([board, rows]) => rows.map((row) => ({ ...row, board: Number(board) })));
  }

  function prepareImport(current, raw) {
    const data = JSON.parse(raw, (_, value) => {
      if (typeof value === "number" && !Number.isFinite(value)) throw new Error("JSON numbers must be finite.");
      return value;
    });
    const isObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
    function checkFields(value, location, integers, strings, flags = []) {
      if (!isObject(value)) throw new Error(`${location} must be an object.`);
      for (const [keys, valid, description] of [
        [integers, Number.isInteger, "an integer"], [strings, (v) => typeof v === "string", "text"],
        [flags, (v) => typeof v === "boolean", "true or false"]
      ]) {
        keys.forEach((key) => {
          if (Object.hasOwn(value, key) && !valid(value[key])) throw new Error(`${location}.${key} must be ${description}.`);
        });
      }
    }
    function checkRows(rows, location) {
      if (!Array.isArray(rows)) throw new Error(`${location} must be a list.`);
      rows.forEach((row, index) => {
        const field = `${location}[${index}]`;
        checkFields(row, field, ["board", "level", "dbl", "tricks", "result", "score", "ns"],
          ["nsPair", "ewPair", "lead", "suit", "declarer"], ["vul"]);
        if (Object.hasOwn(row, "board") && row.board < 1) throw new Error(`${field}.board must be positive.`);
      });
    }
    if (!isObject(data) || !["boards", "traveller", "rubber", "convention", "conventions"].some((key) => Object.hasOwn(data, key))) {
      throw new Error("Choose a Bridge Tools backup with traveller, rubber, or convention data.");
    }
    if (Object.hasOwn(data, "boards")) checkRows(data.boards, "boards");
    if (Object.hasOwn(data, "traveller")) {
      if (!isObject(data.traveller)) throw new Error("traveller must be an object.");
      Object.entries(data.traveller).forEach(([board, rows]) => {
        if (!/^[0-9]+$/.test(board) || !Number.isSafeInteger(Number(board)) || Number(board) < 1) {
          throw new Error("Traveller keys must be positive board numbers.");
        }
        checkRows(rows, `traveller[${board}]`);
      });
    }
    const tallies = ["weAbove", "weBelow", "theyAbove", "theyBelow"];
    if (Object.hasOwn(data, "rubber")) {
      checkFields(data.rubber, "rubber", [...tallies, "weGames", "theyGames"], [], ["finished"]);
      if (!Array.isArray(data.rubber.history)) throw new Error("rubber.history must be a list.");
      data.rubber.history.forEach((deal, index) => checkFields(deal, `rubber.history[${index}]`, tallies, ["note"]));
    }
    for (const key of ["convention", "conventions"]) {
      if (Object.hasOwn(data, key)) checkFields(data[key], key, [], Object.keys(CONV_LABELS));
    }

    const merged = { ...current, ...data };
    for (const key of ["revision", "expectedRevision", "baseRevision"]) delete merged[key];
    if (!Object.hasOwn(data, "boards") && Object.hasOwn(data, "traveller")) {
      merged.boards = flattenTraveller(data.traveller);
    }
    if (Object.hasOwn(data, "boards") || Object.hasOwn(data, "traveller")) delete merged.traveller;
    if (Object.hasOwn(data, "rubber")) merged.rubber = { ...newRubber(), ...data.rubber };
    merged.convention = { ...current.convention, ...(data.convention ?? data.conventions) };
    return merged;
  }

  $("imp-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const raw = await file.text();
      state = prepareImport(state, raw);
      renderTraveller(); renderRubber(); renderConv();
      await saveData("Imported JSON session");
    } catch (err) {
      toast("Import failed: " + err.message);
    }
    e.target.value = "";
  });

  $("clear-trav-btn").addEventListener("click", async () => {
    if (!$("clear-trav-btn").dataset.armed) {
      $("clear-trav-btn").dataset.armed = "1";
      $("clear-trav-btn").textContent = "Click again to confirm clear";
      setTimeout(() => { delete $("clear-trav-btn").dataset.armed; $("clear-trav-btn").textContent = "Clear Traveller"; }, 3500);
      return;
    }
    delete $("clear-trav-btn").dataset.armed;
    $("clear-trav-btn").textContent = "Clear Traveller";
    state.boards = [];
    delete state.traveller;
    renderTraveller();
    await saveData("Traveller cleared");
  });

  $("exp-card-btn").addEventListener("click", () => {
    const lines = ["=== BRIDGE CONVENTION CARD ===", ""];
    Object.keys(CONV_LABELS).forEach((k) => {
      lines.push(CONV_LABELS[k] + ": " + (state.convention[k] || ""));
    });
    download("convention-card.txt", lines.join("\n") + "\n");
  });

  // Persistence
  function showSaveError(message) {
    const error = $("save-error");
    error.textContent = message;
    error.hidden = !message;
  }

  function showConflict(revision, message = "") {
    conflictRevision = revision;
    $("save-conflict").hidden = revision === null;
    $("save-conflict-message").textContent = revision === null ? "" :
      message + " Reloading discards this draft; export it first to keep a copy. Overwriting replaces the entire saved session.";
  }

  function saveData(message, overwriteRevision = null) {
    if (reloadingLatest) return saveQueue;
    const snapshot = JSON.stringify(state);
    saveQueue = saveQueue.then(async () => {
      if (conflictRevision !== null && overwriteRevision === null) return;
      try {
        const response = await fetch("/api/data", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...JSON.parse(snapshot), expectedRevision: overwriteRevision ?? dataRevision })
        });
        if (response.status === 409) {
          const conflict = await response.json();
          showSaveError("");
          showConflict(conflict.currentRevision, conflict.message);
          return;
        }
        if (!response.ok) {
          const details = await response.json().catch(() => ({}));
          throw new Error(details.error || `HTTP ${response.status}`);
        }
        const saved = await response.json();
        dataRevision = saved.revision;
        showConflict(null);
        showSaveError("");
        if (message) toast(message);
      } catch (error) {
        showSaveError("Could not save locally; changes are not saved: " + error.message);
      }
    });
    return saveQueue;
  }

  async function fetchSession() {
    const response = await fetch("/api/data");
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);
    return payload;
  }

  function applySession({ data, presets = {} }) {
    const { revision, expectedRevision, baseRevision, ...loaded } = data;
    if (loaded.traveller) {
      if (!loaded.boards?.length) loaded.boards = flattenTraveller(loaded.traveller);
      delete loaded.traveller;
    }
    state = loaded;
    dataRevision = revision;
    PRESETS = presets;
    const sel = $("preset-select");
    sel.textContent = "";
    Object.keys(PRESETS).forEach((name) => {
      const opt = document.createElement("option");
      opt.value = name; opt.textContent = name;
      sel.appendChild(opt);
    });
  }

  async function resolveConflict(action) {
    const buttons = [$("reload-latest-btn"), $("overwrite-btn")];
    if (conflictRevision === null || buttons[0].disabled) return;
    buttons.forEach((button) => { button.disabled = true; });
    try {
      await action();
    } finally {
      buttons.forEach((button) => { button.disabled = false; });
    }
  }

  $("overwrite-btn").addEventListener("click", () =>
    resolveConflict(() => saveData("Replaced the saved session with this draft", conflictRevision)));

  $("reload-latest-btn").addEventListener("click", () => resolveConflict(async () => {
    reloadingLatest = true;
    const draft = JSON.stringify(state);
    try {
      await saveQueue;
      const latest = await fetchSession();
      if (JSON.stringify(state) !== draft) {
        showSaveError("Reload canceled because you edited this tab while it was loading. Your draft was kept.");
        return;
      }
      applySession(latest);
      renderTraveller();
      renderRubber();
      renderConv();
      showConflict(null);
      showSaveError("");
      toast("Loaded the latest saved session");
    } catch (error) {
      showSaveError("Could not reload the latest session; your draft is still in this tab: " + error.message);
    } finally {
      reloadingLatest = false;
    }
  }));

  async function init() {
    buildScorerPills();
    syncRubberHonoursOptions();
    const writeControls = ["add-trav-btn", "clear-trav-btn", "imp-json-btn", "r-add-btn", "r-new-btn",
      "apply-preset-btn", "save-card-btn"].map($);
    writeControls.forEach((el) => { el.disabled = true; });
    try {
      applySession(await fetchSession());
      showConflict(null);
      writeControls.forEach((el) => { el.disabled = false; });
    } catch (e) {
      showSaveError("Failed to load local data; saving is disabled. " + e.message);
    }
    refreshScorer();
    renderTraveller();
    renderRubber();
    renderConv();
    evalHandUI();
  }

  init();
})();
</script>
</body>
</html>
"""


class DataFileError(OSError):
    """The existing session file could not be loaded safely."""


class SaveConflict(Exception):
    def __init__(self, current_revision: int):
        super().__init__("Another tab saved a newer session. Your changes were not saved.")
        self.current_revision = current_revision


def _validate_fields(value: dict, fields: dict, location: str) -> None:
    for key, kind in fields.items():
        if key in value and type(value[key]) is not kind:
            raise ValueError(f"{location}.{key} must be {kind.__name__}")


def _validate_rows(rows: object, location: str) -> None:
    if not isinstance(rows, list):
        raise ValueError(f"{location} must be a list")
    for index, row in enumerate(rows):
        field = f"{location}[{index}]"
        if not isinstance(row, dict):
            raise ValueError(f"{field} must be an object")
        _validate_fields(row, {
            "board": int, "level": int, "dbl": int, "tricks": int, "result": int,
            "score": int, "ns": int, "vul": bool, "nsPair": str, "ewPair": str,
            "lead": str, "suit": str, "declarer": str,
        }, field)
        if "board" in row and row["board"] < 1:
            raise ValueError(f"{field}.board must be a positive integer")


def _normalize_data(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("session data must be a JSON object")
    data = copy.deepcopy(DEFAULT_DATA)
    data.update(value)
    _validate_rows(data["boards"], "boards")
    if "traveller" in data:
        if not isinstance(data["traveller"], dict):
            raise ValueError("traveller must be an object")
        for board, rows in data["traveller"].items():
            if not (isinstance(board, str) and board.isascii() and board.isdecimal() and board.strip("0")):
                raise ValueError("traveller keys must be positive board numbers")
            _validate_rows(rows, f"traveller[{board}]")

    rubber = data["rubber"]
    if not isinstance(rubber, dict) or not isinstance(rubber.get("history"), list):
        raise ValueError("rubber must be an object with a history list")
    rubber_scores = {"weAbove": int, "theyAbove": int, "weBelow": int, "theyBelow": int}
    _validate_fields(rubber, {**rubber_scores, "weGames": int, "theyGames": int, "finished": bool}, "rubber")
    for index, deal in enumerate(rubber["history"]):
        location = f"rubber.history[{index}]"
        if not isinstance(deal, dict):
            raise ValueError(f"{location} must be an object")
        _validate_fields(deal, {**rubber_scores, "note": str}, location)
    data["rubber"] = {**DEFAULT_DATA["rubber"], **rubber}

    for section in ("convention", "conventions"):
        if section in data:
            if not isinstance(data[section], dict):
                raise ValueError(f"{section} must be an object")
            _validate_fields(data[section], dict.fromkeys(DEFAULT_DATA["convention"], str), section)
    data["convention"] = {**DEFAULT_DATA["convention"], **data["convention"]}
    return data


def _invalid_json_constant(_value: str) -> None:
    raise ValueError("JSON numbers must be finite")


def _json_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("JSON numbers must be finite")
    return number


def _decode_json(text: str) -> object:
    return json.loads(text, parse_constant=_invalid_json_constant, parse_float=_json_float)


def _read_data(target: Path) -> dict:
    try:
        raw = target.read_text(encoding="utf-8")
    except FileNotFoundError:
        return copy.deepcopy(DEFAULT_DATA)
    except (OSError, UnicodeError) as exc:
        raise DataFileError("Could not read the existing session file; it was left untouched.") from exc
    try:
        data = _normalize_data(_decode_json(raw))
        if type(data["revision"]) is not int or data["revision"] < 0:
            raise ValueError("revision must be a non-negative integer")
        return data
    except (ValueError, RecursionError) as exc:
        raise DataFileError(f"Invalid existing session data: {exc}. The file was left untouched.") from exc


def load_data(path: Path | None = None) -> dict:
    with DATA_LOCK:
        return _read_data(path or DATA)


def save_data_atomic(data: object, path: Path | None = None) -> int:
    """Atomically save UTF-8 JSON to disk so crashes never corrupt user data."""
    target = path or DATA
    normalized = _normalize_data(data)
    expected_revisions = [normalized.pop(key) for key in ("expectedRevision", "baseRevision") if key in normalized]
    with DATA_LOCK:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.with_name(target.name + ".lock").open("a") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            current_revision = _read_data(target)["revision"]
            if any(type(expected) is not int or expected != current_revision for expected in expected_revisions):
                raise SaveConflict(current_revision)
            new_revision = normalized["revision"] = current_revision + 1
            payload = (json.dumps(normalized, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
            _replace_data_file(target, payload)
            return new_revision


def _replace_data_file(target: Path, payload: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".bridge-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _is_localhost_host(host_header: str) -> bool:
    match = LOCAL_HOST.fullmatch(host_header)
    return bool(match and (match[1] is None or int(match[1]) <= 65535))


def _is_localhost_origin(origin: str) -> bool:
    scheme, separator, host = origin.partition("://")
    return bool(separator and scheme.lower() in ("http", "https") and _is_localhost_host(host))


def make_handler(data_path: Path | None = None):
    class BridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status: int, message: str) -> None:
            self._send(status, json.dumps({"error": message}).encode("utf-8"), "application/json")

        def do_GET(self):
            if not _is_localhost_host(self.headers.get("Host", "")):
                self._send(403, b'{"error":"forbidden host"}', "application/json")
                return
            if self.path == "/api/health":
                payload = json.dumps({"ok": True, "app": "omarchy-bridge-tools", "version": __version__}).encode("utf-8")
                self._send(200, payload, "application/json")
                return
            if self.path == "/api/data":
                try:
                    data = load_data(data_path)
                    payload = json.dumps(
                        {"data": data, "presets": CONVENTION_PRESETS}, ensure_ascii=False,
                    ).encode("utf-8")
                except (DataFileError, UnicodeError, RecursionError) as exc:
                    self._error(500, f"Could not load session data: {exc}")
                    return
                self._send(200, payload, "application/json; charset=utf-8")
                return
            if self.path in ("/", "/index.html"):
                self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            self._send(404, b"Not found", "text/plain; charset=utf-8")

        def do_POST(self):
            if not _is_localhost_host(self.headers.get("Host", "")):
                self._send(403, b'{"error":"forbidden host"}', "application/json")
                return
            if self.path != "/api/data":
                self._send(404, b'{"error":"not found"}', "application/json")
                return
            origin = self.headers.get("Origin")
            if origin is not None and not _is_localhost_origin(origin):
                self._error(403, "forbidden origin")
                return
            media_type = self.headers.get("Content-Type", "").partition(";")[0].strip().lower()
            if media_type != "application/json":
                self._error(415, "Content-Type must be application/json")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send(400, b'{"error":"invalid content-length"}', "application/json")
                return
            if length < 0 or length > MAX_POST_BYTES:
                self._send(413, b'{"error":"payload too large"}', "application/json")
                return
            raw = self.rfile.read(length)
            try:
                parsed = _decode_json(raw.decode("utf-8"))
                revision = save_data_atomic(parsed, data_path)
            except SaveConflict as exc:
                payload = json.dumps({
                    "error": "conflict", "message": str(exc), "currentRevision": exc.current_revision,
                }).encode("utf-8")
                self._send(409, payload, "application/json")
                return
            except (ValueError, RecursionError) as exc:
                self._error(400, f"Invalid session data: {exc}")
                return
            except DataFileError as exc:
                self._error(500, str(exc))
                return
            except OSError:
                self._error(500, "Could not save the session file.")
                return
            self._send(200, json.dumps({"status": "ok", "revision": revision}).encode("utf-8"), "application/json")

    return BridgeHandler


def _server_already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as resp:
            info = json.loads(resp.read().decode("utf-8"))
            return bool(info.get("app") == "omarchy-bridge-tools")
    except Exception:
        return False


def run_selftest() -> int:
    assert duplicate_score(4, "S", vulnerable=True, tricks=11) == 650
    assert duplicate_score(4, "S", vulnerable=True, tricks=9) == -100
    assert duplicate_score(0, "NT", passed_out=True) == 0
    assert board_info(1) == {"board": 1, "dealer": "N", "vul": "None", "ns_vul": False, "ew_vul": False}
    assert board_info(4)["vul"] == "Both" and board_info(4)["dealer"] == "W"
    assert imps(430) == 10 and imps(-90) == -3 and imps(0) == 0
    assert matchpoints([420, 420, 170, -50]) == [(5, 83.3), (5, 83.3), (2, 33.3), (0, 0.0)]
    assert rubber_score(4, "H", result=1)["below"] == 120
    assert evaluate_hand("AKJ4", "Q92", "T85", "K73")["hcp"] == 13
    print("selftest: PASS")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="omarchy-bridge-tools",
        description="Offline Duplicate & Rubber Bridge Scorer, Club Traveller, "
                    "Hand Evaluator, and Convention Card for Omarchy.",
    )
    p.add_argument("--port", type=int, default=os.environ.get("BRIDGE_TOOLS_PORT", "8795"),
                   help="localhost port (default: 8795)")
    p.add_argument("--no-browser", action="store_true",
                   help="do not open a web browser automatically")
    p.add_argument("--score", metavar="CONTRACT",
                   help="quick CLI duplicate score (e.g. --score 4S --vul --result 1)")
    p.add_argument("--vul", action="store_true", help="mark declarer vulnerable for --score")
    p.add_argument("--tricks", type=int, default=None, help="tricks taken (0-13) for --score")
    p.add_argument("--result", type=int, default=None, help="over/undertricks (e.g. +1, -2) for --score")
    p.add_argument("--board", type=int, default=None, help="print official dealer & vulnerability for board N")
    p.add_argument("--selftest", action="store_true", help="run built-in checks and exit")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    if args.selftest:
        return run_selftest()
    try:
        if args.board is not None:
            info = board_info(args.board)
            if args.score is None:
                print(f"Board {info['board']}: Dealer {info['dealer']}, Vulnerability {info['vul']}")
                return 0
        if args.score is not None:
            level, suit, dbl = parse_contract(args.score)
            if level == 0 and args.tricks is not None:
                parser.error("--tricks cannot be used with a passed-out contract")
            bd = duplicate_score_breakdown(
                level, suit, doubled=dbl, vulnerable=args.vul,
                tricks=args.tricks, result=args.result, passed_out=(level == 0),
            )
            print(f"{args.score.upper()} ({'Vul' if args.vul else 'NV'}): {bd['total']:+d}")
            return 0
    except ValueError as exc:
        parser.error(str(exc))

    open_browser = not args.no_browser and os.environ.get("BRIDGE_TOOLS_NO_BROWSER") != "1"

    # Single-instance check: if already running, just open the URL cleanly!
    if args.port and _server_already_running(args.port):
        url = f"http://127.0.0.1:{args.port}/"
        print(f"Bridge Tools already running at {url}", flush=True)
        if open_browser:
            webbrowser.open(url)
        return 0

    class ReusableServer(ThreadingHTTPServer):
        allow_reuse_address = True

    try:
        srv = ReusableServer(("127.0.0.1", args.port), make_handler())
    except OSError as exc:
        parser.exit(1, f"{parser.prog}: could not bind to 127.0.0.1:{args.port}: {exc.strerror or exc}\n")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Bridge Tools {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nBridge Tools stopped.")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
