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
import json
import os
import sys
import tempfile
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
}
* { box-sizing: border-box; }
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
  font: inherit; font-size: 16px; padding: 7px 10px; background: #fff;
  color: var(--ink); border: 1.5px solid #bfa996; border-radius: 6px;
}
textarea { width: 100%; min-height: 62px; resize: vertical; }
.pill-group { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.badge {
  display: inline-block; padding: 3px 10px; border-radius: 999px;
  font-size: 13px; font-weight: 700; background: var(--soft); color: var(--ink);
  border: 1px solid var(--rule);
}
.badge.vul { background: #fbe2e6; color: var(--red); border-color: #e6aeb8; }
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
  background: #fffdf9; border: 2px solid var(--ink); border-radius: 8px;
  max-width: 560px; margin: 14px 0;
}
.rubber-divider { background: var(--ink); }
.rubber-col { padding: 12px 16px; }
.rubber-col h4 { margin: 0 0 8px; text-align: center; font-size: 18px; border-bottom: 1px solid var(--rule); padding-bottom: 4px; }
.rubber-above { min-height: 90px; border-bottom: 3px solid var(--ink); padding-bottom: 8px; margin-bottom: 8px; text-align: right; }
.rubber-below { min-height: 70px; text-align: right; }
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
@media print {
  header { background: #fff; color: #000; border-bottom: 2px solid #000; padding: 8px 0; }
  nav.tabs, button, .no-print, #toast { display: none !important; }
  body { background: #fff; font-size: 13px; }
  .card { border: 0; box-shadow: none; padding: 4px 0; margin: 0; }
  .conv-grid { grid-template-columns: 1fr 1fr; gap: 8px; }
  textarea { border: 1px solid #bbb; min-height: 40px; font-size: 12px; }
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
    <button type="button" class="tab-btn active" data-tab="scorer">Duplicate Scorer</button>
    <button type="button" class="tab-btn" data-tab="traveller">Traveller &amp; Standings</button>
    <button type="button" class="tab-btn" data-tab="rubber">Rubber Bridge</button>
    <button type="button" class="tab-btn" data-tab="hand">Hand Evaluator &amp; Ref</button>
    <button type="button" class="tab-btn" data-tab="card">Convention Card</button>
  </nav>

  <!-- TAB 1: DUPLICATE SCORER -->
  <section id="tab-scorer" class="card">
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
  <section id="tab-traveller" class="card hidden">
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
  <section id="tab-rubber" class="card hidden">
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
        <select id="r-hon"><option value="0">None (0)</option><option value="100">4 Honours / 4 Aces (100)</option><option value="150">All 5 Honours (150)</option></select>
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
  <section id="tab-hand" class="card hidden">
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
        <div class="score-box" id="h-out"></div>
      </div>
      <div>
        <h3>Duplicate Scoring Quick Cheat Sheet</h3>
        <table>
          <tr><th>Contract</th><th class="num">NV</th><th class="num">Vul</th></tr>
          <tr><td>Partscore bonus (trick score &lt; 100)</td><td class="num">+50</td><td class="num">+50</td></tr>
          <tr><td>Game bonus (3NT, 4♥/♠, 5♣/♦)</td><td class="num">+300</td><td class="num">+500</td></tr>
          <tr><td>Small slam (6-level)</td><td class="num">+500</td><td class="num">+750</td></tr>
          <tr><td>Grand slam (7-level)</td><td class="num">+1000</td><td class="num">+1500</td></tr>
          <tr><td>Undertricks (undoubled)</td><td class="num">-50 each</td><td class="num">-100 each</td></tr>
          <tr><td>Undertricks (doubled: 1 / 2 / 3 / 4+)</td><td class="num">-100/-300/-500/-300</td><td class="num">-200/-500/-800/-300</td></tr>
          <tr><td>Doubled / Redoubled insult (making)</td><td class="num">+50 / +100</td><td class="num">+50 / +100</td></tr>
          <tr><td>Overtricks (X / XX)</td><td class="num">+100 / +200</td><td class="num">+200 / +400</td></tr>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 5: CONVENTION CARD -->
  <section id="tab-card" class="card hidden">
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
  let scorer = { level: 4, suit: "H", decl: "S", dbl: 0, vul: false };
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
    return { total, text: parts.join(" · "), res };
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
    const avg = trimmed.reduce((a, b) => a + b, 0) / trimmed.length;
    return Math.round(avg / 10) * 10;
  }

  function formatContract(level, suit, dbl, res) {
    if (level === 0) return "Pass";
    const dblStr = dbl === 1 ? "X" : dbl === 2 ? "XX" : "";
    const resStr = res === 0 ? "=" : res > 0 ? `+${res}` : `${res}`;
    return `${level}${SUIT_SYM[suit] || suit}${dblStr} ${resStr}`;
  }

  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      ["scorer", "traveller", "rubber", "hand", "card"].forEach((t) => {
        $("tab-" + t).classList.toggle("hidden", t !== btn.dataset.tab);
      });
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
      nsPair: $("s-ns").value.trim() || "NS",
      ewPair: $("s-ew").value.trim() || "EW",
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
    state.boards.push(entry);
    await saveData("Added Board " + entry.board + " to traveller");
    renderTraveller();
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
    state.boards.forEach((row, idx) => {
      const bn = Number(row.board) || 1;
      if (!byBoard.has(bn)) byBoard.set(bn, []);
      byBoard.get(bn).push({ row, idx });
    });

    const pairStats = new Map();
    const ensurePair = (name) => {
      if (!pairStats.has(name)) pairStats.set(name, { pair: name, boards: 0, mp: 0, maxMp: 0, butler: 0 });
      return pairStats.get(name);
    };

    const sortedBoards = Array.from(byBoard.keys()).sort((a, b) => a - b);
    sortedBoards.forEach((bn) => {
      const items = byBoard.get(bn);
      const nsScores = items.map((x) => Number(x.row.ns) || 0);
      const datum = butlerDatum(nsScores);
      const top = 2 * Math.max(0, items.length - 1);
      const meta = boardMeta(bn);

      const h3 = document.createElement("h3");
      h3.textContent = `Board ${bn}  (Dealer ${meta.dealer} · Vul ${meta.vul}${items.length > 1 ? ` · Butler datum ${datum >= 0 ? "+" : ""}${datum}` : ""})`;
      bBox.appendChild(h3);

      const tbl = document.createElement("table");
      const hdr = document.createElement("tr");
      ["NS", "EW", "Contract", "By", "Lead", "NS", "EW", "MP", "%", "Butler", ""].forEach((t, i) => {
        hdr.appendChild(cell("th", t, i >= 5 && i <= 9 ? "num" : ""));
      });
      tbl.appendChild(hdr);

      items.forEach(({ row, idx }, i) => {
        const s = Number(row.ns) || 0;
        let mp = 0;
        nsScores.forEach((o, j) => { if (j !== i) mp += (s > o ? 2 : s === o ? 1 : 0); });
        const pct = top > 0 ? ((100 * mp) / top).toFixed(1) : "100.0";
        const bImp = items.length > 1 ? calcImps(s - datum) : 0;

        if (row.nsPair) {
          const st = ensurePair(String(row.nsPair));
          st.boards += 1; st.mp += mp; st.maxMp += top; st.butler += bImp;
        }
        if (row.ewPair) {
          const st = ensurePair(String(row.ewPair));
          st.boards += 1; st.mp += (top - mp); st.maxMp += top; st.butler -= bImp;
        }

        const tr = document.createElement("tr");
        tr.appendChild(cell("td", String(row.nsPair || "")));
        tr.appendChild(cell("td", String(row.ewPair || "")));
        const res = typeof row.result === "number" ? row.result : (Number(row.tricks) - (6 + Number(row.level)));
        const cTd = cell("td", formatContract(Number(row.level), row.suit, Number(row.dbl) || 0, res),
          row.suit === "H" || row.suit === "D" ? "red" : "black");
        tr.appendChild(cTd);
        tr.appendChild(cell("td", String(row.declarer || "")));
        tr.appendChild(cell("td", String(row.lead || "")));
        tr.appendChild(cell("td", s > 0 ? `+${s}` : String(s), "num"));
        tr.appendChild(cell("td", -s > 0 ? `+${-s}` : String(-s), "num"));
        tr.appendChild(cell("td", String(mp), "num"));
        tr.appendChild(cell("td", pct + "%", "num"));
        tr.appendChild(cell("td", bImp > 0 ? `+${bImp}` : String(bImp), "num"));

        const actTd = document.createElement("td");
        actTd.className = "no-print";
        const delBtn = document.createElement("button");
        delBtn.type = "button"; delBtn.className = "secondary sm"; delBtn.textContent = "✕";
        delBtn.title = "Delete this row";
        delBtn.addEventListener("click", async () => {
          state.boards.splice(idx, 1);
          await saveData("Deleted board entry");
          renderTraveller();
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
      pct: st.maxMp > 0 ? (100 * st.mp) / st.maxMp : 100.0
    })).sort((a, b) => b.pct - a.pct || b.mp - a.mp || a.pair.localeCompare(b.pair));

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
        tr.appendChild(cell("td", String(idx + 1)));
        tr.appendChild(cell("td", r.pair));
        tr.appendChild(cell("td", String(r.boards), "num"));
        tr.appendChild(cell("td", String(r.mp), "num"));
        tr.appendChild(cell("td", String(r.maxMp), "num"));
        tr.appendChild(cell("td", r.pct.toFixed(1) + "%", "num"));
        tr.appendChild(cell("td", r.butler > 0 ? `+${r.butler}` : String(r.butler), "num"));
        tbl.appendChild(tr);
      });
      sBox.appendChild(tbl);
    }
  }

  // Rubber Bridge
  function ensureRubber() {
    if (!state.rubber) {
      state.rubber = { weGames: 0, theyGames: 0, weBelow: 0, theyBelow: 0, weAbove: 0, theyAbove: 0, history: [], finished: false };
    }
    return state.rubber;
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
      items.forEach((line) => {
        const d = document.createElement("div");
        d.textContent = line;
        el.appendChild(d);
      });
    };

    fillLines($("r-we-above"), rb.history.filter((h) => h.weAbove > 0).map((h) => `+${h.weAbove} (${h.note})`));
    fillLines($("r-we-below"), rb.history.filter((h) => h.weBelow > 0).map((h) => `+${h.weBelow} (${h.note})`));
    fillLines($("r-they-above"), rb.history.filter((h) => h.theyAbove > 0).map((h) => `+${h.theyAbove} (${h.note})`));
    fillLines($("r-they-below"), rb.history.filter((h) => h.theyBelow > 0).map((h) => `+${h.theyBelow} (${h.note})`));

    const weTot = rb.weAbove + rb.weBelow;
    const theyTot = rb.theyAbove + rb.theyBelow;
    $("r-we-total").textContent = String(weTot);
    $("r-they-total").textContent = String(theyTot);
    $("rubber-status").textContent = rb.finished
      ? `Rubber complete! Final: We ${weTot} — They ${theyTot} (${weTot >= theyTot ? "We" : "They"} win by ${Math.abs(weTot - theyTot)}). Click 'New Rubber' to start another.`
      : `Games: We ${rb.weGames} — They ${rb.theyGames} · Current partscore below: We ${rb.weBelow} / They ${rb.theyBelow}`;
  }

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
    const res = tricks - (6 + level);
    const note = formatContract(level, suit, dbl, res);

    let weAbove = 0, weBelow = 0, theyAbove = 0, theyBelow = 0;
    if (res < 0) {
      const pen = -scoreBreakdown(level, suit, dbl, vul, tricks).total;
      if (side === "we") { theyAbove = pen; weAbove = hon; }
      else { weAbove = pen; theyAbove = hon; }
    } else {
      const base = suit === "NT" ? 40 + 30 * (level - 1) : ({ C: 20, D: 20, H: 30, S: 30 }[suit] * level);
      const below = base * [1, 2, 4][dbl];
      let above = hon + (dbl === 1 ? 50 : dbl === 2 ? 100 : 0);
      if (level === 6) above += vul ? 750 : 500;
      if (level === 7) above += vul ? 1500 : 1000;
      if (res > 0) {
        if (dbl === 0) above += res * (suit === "H" || suit === "S" || suit === "NT" ? 30 : 20);
        else if (dbl === 1) above += res * (vul ? 200 : 100);
        else above += res * (vul ? 400 : 200);
      }
      if (side === "we") { weBelow = below; weAbove = above; }
      else { theyBelow = below; theyAbove = above; }
    }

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
    await saveData("Rubber deal scored");
    renderRubber();
  });

  $("r-new-btn").addEventListener("click", async () => {
    state.rubber = { weGames: 0, theyGames: 0, weBelow: 0, theyBelow: 0, weAbove: 0, theyAbove: 0, history: [], finished: false };
    await saveData("Started new rubber");
    renderRubber();
  });

  // Hand Evaluator
  function evalHandUI() {
    const clean = (raw) => Array.from(new Set(String(raw || "").toUpperCase().replace(/10/g, "T").split("").filter((c) => "AKQJT98765432".includes(c)))).join("");
    const suits = [clean($("h-s").value), clean($("h-h").value), clean($("h-d").value), clean($("h-c").value)];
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
    const lens = suits.map((s) => s.length);
    const total = lens.reduce((a, b) => a + b, 0);
    const sorted = lens.slice().sort((a, b) => b - a).join("");
    const bal = ["4333", "4432", "5332"].includes(sorted);
    const isAcol = $("h-sys").value === "Acol";
    const [sl, hl, dl, cl] = lens;
    let sug = "Pass";
    if (hcp >= 23 || (isAcol && hcp >= 22 && !bal)) sug = "2♣ (Strong artificial)";
    else if (bal && hcp >= 20 && hcp <= 22) sug = "2NT (20–22 balanced)";
    else if (isAcol && bal && hcp >= 12 && hcp <= 14) sug = "1NT (Acol 12–14 weak NT)";
    else if (!isAcol && bal && hcp >= 15 && hcp <= 17) sug = "1NT (SAYC 15–17 strong NT)";
    else if (hcp >= 12 || (hcp + lenPts >= 13 && hcp >= 10)) {
      const m = isAcol ? 4 : 5;
      if (sl >= m && sl >= hl && sl >= dl && sl >= cl) sug = "1♠";
      else if (hl >= m && hl >= dl && hl >= cl) sug = "1♥";
      else if (dl > cl || (dl === cl && dl >= 4)) sug = "1♦";
      else sug = "1♣";
    } else if (hcp >= 6 && hcp <= 10) {
      if (sl >= 7) sug = "3♠ (Pre-empt)";
      else if (hl >= 7) sug = "3♥ (Pre-empt)";
      else if (dl >= 7) sug = "3♦ (Pre-empt)";
      else if (cl >= 7) sug = "3♣ (Pre-empt)";
      else if (sl === 6) sug = "2♠ (Weak Two)";
      else if (hl === 6) sug = "2♥ (Weak Two)";
      else if (dl === 6) sug = "2♦ (Weak Two)";
    }

    const out = $("h-out");
    out.textContent = "";
    const big = document.createElement("div");
    big.className = "big";
    big.textContent = `${hcp} HCP · ${sug}`;
    const det = document.createElement("div");
    det.className = "detail";
    det.textContent = `Shape: ${lens.join("-")} (${bal ? "Balanced" : "Unbalanced"}) · Cards: ${total}${total !== 13 ? " (not 13!)" : ""}`;
    const brk = document.createElement("div");
    brk.className = "breakdown";
    brk.textContent = `Length points: +${lenPts} (Total ${hcp + lenPts}) · Shortage points: +${shortPts} · Losing Trick Count (LTC): ${ltc}`;
    out.append(big, det, brk);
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
      ta.addEventListener("input", () => { state.convention[k] = ta.value; });
      wrap.appendChild(ta);
      grid.appendChild(wrap);
    });
  }

  $("apply-preset-btn").addEventListener("click", async () => {
    const name = $("preset-select").value;
    if (PRESETS[name]) {
      state.convention = Object.assign({}, PRESETS[name]);
      renderConv();
      await saveData("Applied " + name + " preset");
    }
  });
  $("save-card-btn").addEventListener("click", () => saveData("Convention card saved locally"));

  // CSV / JSON Export & Import
  function csvCell(v) {
    const s = String(v == null ? "" : v);
    return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function download(name, text, mime) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: mime || "text/plain;charset=utf-8" }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  $("exp-csv-btn").addEventListener("click", () => {
    const rows = [["board","dealer","vul","nsPair","ewPair","contract","declarer","lead","nsScore","ewScore"]];
    state.boards.forEach((b) => {
      const meta = boardMeta(b.board);
      const res = typeof b.result === "number" ? b.result : (Number(b.tricks) - (6 + Number(b.level)));
      rows.push([
        b.board, meta.dealer, meta.vul, b.nsPair, b.ewPair,
        formatContract(Number(b.level), b.suit, Number(b.dbl) || 0, res),
        b.declarer, b.lead || "", b.ns, -b.ns
      ]);
    });
    download("bridge-traveller.csv", rows.map((r) => r.map(csvCell).join(",")).join("\n") + "\n", "text/csv;charset=utf-8");
  });

  $("exp-json-btn").addEventListener("click", () => {
    download("bridge-tools-backup.json", JSON.stringify(state, null, 2) + "\n", "application/json");
  });

  $("imp-json-btn").addEventListener("click", () => $("imp-file").click());
  $("imp-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      if (Array.isArray(parsed.boards)) state.boards = parsed.boards;
      if (parsed.convention && typeof parsed.convention === "object") state.convention = Object.assign({}, state.convention, parsed.convention);
      if (parsed.rubber && typeof parsed.rubber === "object") state.rubber = parsed.rubber;
      await saveData("Imported JSON session");
      renderTraveller(); renderRubber(); renderConv();
    } catch (err) {
      toast("Invalid JSON file");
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
    await saveData("Traveller cleared");
    renderTraveller();
  });

  $("exp-card-btn").addEventListener("click", () => {
    const lines = ["=== BRIDGE CONVENTION CARD ===", ""];
    Object.keys(CONV_LABELS).forEach((k) => {
      lines.push(CONV_LABELS[k] + ": " + (state.convention[k] || ""));
    });
    download("convention-card.txt", lines.join("\n") + "\n");
  });

  // Persistence
  async function saveData(message) {
    try {
      const res = await fetch("/api/data", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(state)
      });
      if (!res.ok) throw new Error("Save failed");
      if (message) toast(message);
    } catch (e) {
      toast("Could not save locally");
    }
  }

  async function init() {
    buildScorerPills();
    try {
      const payload = await (await fetch("/api/data")).json();
      state = payload.data || payload;
      PRESETS = payload.presets || {};
      const sel = $("preset-select");
      sel.textContent = "";
      Object.keys(PRESETS).forEach((name) => {
        const opt = document.createElement("option");
        opt.value = name; opt.textContent = name;
        sel.appendChild(opt);
      });
    } catch (e) {
      toast("Failed to load local data");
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


def load_data(path: Path | None = None) -> dict:
    target = path or DATA
    data = copy.deepcopy(DEFAULT_DATA)
    if target.exists():
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                if isinstance(loaded.get("boards"), list):
                    data["boards"] = loaded["boards"]
                if isinstance(loaded.get("rubber"), dict):
                    data["rubber"].update(loaded["rubber"])
                if isinstance(loaded.get("convention"), dict):
                    data["convention"].update(loaded["convention"])
        except (OSError, ValueError, TypeError):
            pass
    return data


def save_data_atomic(data: dict, path: Path | None = None) -> None:
    """Atomically save UTF-8 JSON to disk so crashes never corrupt user data."""
    target = path or DATA
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".bridge-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _is_localhost_host(host_header: str) -> bool:
    host = (host_header or "").split(":")[0].strip().lower()
    return host in ("127.0.0.1", "localhost", "[::1]", "")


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

        def do_GET(self):
            if not _is_localhost_host(self.headers.get("Host", "")):
                self._send(403, b'{"error":"forbidden host"}', "application/json")
                return
            if self.path == "/api/health":
                payload = json.dumps({"ok": True, "app": "omarchy-bridge-tools", "version": __version__}).encode("utf-8")
                self._send(200, payload, "application/json")
                return
            if self.path == "/api/data":
                payload = json.dumps(
                    {"data": load_data(data_path), "presets": CONVENTION_PRESETS},
                    ensure_ascii=False,
                ).encode("utf-8")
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
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send(400, b'{"error":"invalid content-length"}', "application/json")
                return
            if length < 0 or length > MAX_POST_BYTES:
                self._send(413, b'{"error":"payload too large"}', "application/json")
                return
            raw = self.rfile.read(length) if length else b"{}"
            try:
                parsed = json.loads(raw.decode("utf-8"))
                if not isinstance(parsed, dict):
                    raise ValueError("expected JSON object")
            except (UnicodeDecodeError, ValueError):
                self._send(400, b'{"error":"invalid json"}', "application/json")
                return
            save_data_atomic(parsed, data_path)
            self._send(200, b'{"ok":true}', "application/json")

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
    p.add_argument("--port", type=int, default=int(os.environ.get("BRIDGE_TOOLS_PORT", "8795")),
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
    args = build_parser().parse_args(argv)
    if args.selftest:
        return run_selftest()
    if args.board is not None and not args.score:
        info = board_info(args.board)
        print(f"Board {info['board']}: Dealer {info['dealer']}, Vulnerability {info['vul']}")
        return 0
    if args.score:
        level, suit, dbl = parse_contract(args.score)
        bd = duplicate_score_breakdown(
            level, suit, doubled=dbl, vulnerable=args.vul,
            tricks=args.tricks, result=args.result, passed_out=(level == 0),
        )
        print(f"{args.score.upper()} ({'Vul' if args.vul else 'NV'}): {bd['total']:+d}")
        return 0

    url = f"http://127.0.0.1:{args.port}/"
    open_browser = not args.no_browser and os.environ.get("BRIDGE_TOOLS_NO_BROWSER") != "1"

    # Single-instance check: if already running, just open the URL cleanly!
    if _server_already_running(args.port):
        print(f"Bridge Tools already running at {url}", flush=True)
        if open_browser:
            webbrowser.open(url)
        return 0

    class ReusableServer(ThreadingHTTPServer):
        allow_reuse_address = True

    srv = ReusableServer(("127.0.0.1", args.port), make_handler())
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
