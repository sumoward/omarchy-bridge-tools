"""Duplicate & Rubber Bridge scoring, board vulnerability, IMPs, matchpoints, and hand evaluation.

Pure Python standard library only — no I/O, fully deterministic and unit-testable.
"""

from __future__ import annotations

import re

SUITS: dict[str, int | None] = {"C": 20, "D": 20, "H": 30, "S": 30, "NT": None}
DEALERS: tuple[str, ...] = ("N", "E", "S", "W")

# Official 16-board duplicate vulnerability cycle (boards 1..16 repeat).
VUL_CYCLE: tuple[str, ...] = (
    "None", "NS", "EW", "Both",
    "NS", "EW", "Both", "None",
    "EW", "Both", "None", "NS",
    "Both", "None", "NS", "EW",
)

# Official WBF/ACBL/EBU IMP threshold lower bounds (1..24 IMPs).
IMP_BOUNDS: tuple[int, ...] = (
    20, 50, 90, 130, 170, 220, 270, 320, 370, 430, 500, 600,
    750, 900, 1100, 1300, 1500, 1750, 2000, 2250, 2500, 3000, 3500, 4000,
)

# Legacy alias retained for callers importing IMP_TABLE.
IMP_TABLE: list[tuple[int, int]] = [(0, 0)] + [
    (bound, idx) for idx, bound in enumerate(IMP_BOUNDS, 1)
]

HCP_VALUES: dict[str, int] = {"A": 4, "K": 3, "Q": 2, "J": 1}


def board_info(board: int) -> dict[str, object]:
    """Return official duplicate dealer & vulnerability for *board* (1-based)."""
    if not isinstance(board, int) or board < 1:
        raise ValueError("board must be a positive integer")
    idx = (board - 1) % 16
    dealer = DEALERS[(board - 1) % 4]
    vul = VUL_CYCLE[idx]
    return {
        "board": board,
        "dealer": dealer,
        "vul": vul,
        "ns_vul": vul in ("NS", "Both"),
        "ew_vul": vul in ("EW", "Both"),
    }


def is_vulnerable(board: int, declarer: str) -> bool:
    """True if *declarer* ('N','S','E','W') is vulnerable on *board*."""
    d = declarer.strip().upper()
    if d not in DEALERS:
        raise ValueError("declarer must be N, E, S, or W")
    info = board_info(board)
    return bool(info["ns_vul"] if d in ("N", "S") else info["ew_vul"])


def _normalize_suit(suit: str) -> str:
    s = (suit or "").strip().upper()
    s = {"♣": "C", "♦": "D", "♥": "H", "♠": "S", "N": "NT"}.get(s, s)
    if s not in SUITS:
        raise ValueError("suit must be C, D, H, S, or NT")
    return s


def _resolve_result(level: int, tricks: int | None, result: int | None) -> int:
    if tricks is not None:
        if not (0 <= tricks <= 13):
            raise ValueError("tricks must be between 0 and 13")
        computed = tricks - (6 + level)
        if result is not None and result != computed:
            raise ValueError("conflicting tricks and result arguments")
        return computed
    if result is None:
        return 0
    if not (-(6 + level) <= result <= 7 - level):
        raise ValueError(f"result {result} impossible for a {level}-level contract")
    return result


def duplicate_score_breakdown(
    level: int,
    suit: str = "NT",
    doubled: int = 0,
    vulnerable: bool = False,
    tricks: int | None = None,
    result: int | None = None,
    passed_out: bool = False,
) -> dict[str, int]:
    """Return full itemized Laws of Duplicate Bridge score breakdown.

    Supports passed-out boards (``passed_out=True`` or ``level=0`` -> total 0).
    When ``tricks`` is supplied, it always takes effect (fixing the previous
    default-argument bug where ``result=0`` silently masked ``tricks``).
    """
    if passed_out or level == 0:
        return {
            "total": 0,
            "trick_score": 0,
            "game_or_partscore": 0,
            "slam_bonus": 0,
            "insult": 0,
            "overtricks": 0,
            "undertricks": 0,
            "result": 0,
        }

    norm_suit = _normalize_suit(suit)
    if not (1 <= level <= 7):
        raise ValueError("level must be 1-7 (or 0 / passed_out=True)")
    if doubled not in (0, 1, 2):
        raise ValueError("doubled must be 0, 1, or 2")

    res = _resolve_result(level, tricks, result)

    if res < 0:
        under = -res
        if doubled == 0:
            pen = under * (100 if vulnerable else 50)
        elif vulnerable:
            # 1st down: 200; each subsequent: 300 (redoubled x2)
            pen = 200 + (under - 1) * 300
            if doubled == 2:
                pen *= 2
        else:
            # Non-vul doubled: 1st 100, 2nd & 3rd +200 each (300, 500), 4th+ +300 each
            if under == 1:
                pen = 100
            elif under == 2:
                pen = 300
            elif under == 3:
                pen = 500
            else:
                pen = 500 + (under - 3) * 300
            if doubled == 2:
                pen *= 2
        return {
            "total": -pen,
            "trick_score": 0,
            "game_or_partscore": 0,
            "slam_bonus": 0,
            "insult": 0,
            "overtricks": 0,
            "undertricks": -pen,
            "result": res,
        }

    base = (40 + 30 * (level - 1)) if norm_suit == "NT" else (int(SUITS[norm_suit]) * level)
    trick_score = base * (1, 2, 4)[doubled]
    game_or_part = (500 if vulnerable else 300) if trick_score >= 100 else 50
    slam_bonus = 0
    if level == 6:
        slam_bonus = 750 if vulnerable else 500
    elif level == 7:
        slam_bonus = 1500 if vulnerable else 1000
    insult = (0, 50, 100)[doubled]
    overtricks = 0
    if res > 0:
        if doubled == 0:
            per = 30 if norm_suit in ("H", "S", "NT") else 20
            overtricks = res * per
        elif doubled == 1:
            overtricks = res * (200 if vulnerable else 100)
        else:
            overtricks = res * (400 if vulnerable else 200)

    total = trick_score + game_or_part + slam_bonus + insult + overtricks
    return {
        "total": total,
        "trick_score": trick_score,
        "game_or_partscore": game_or_part,
        "slam_bonus": slam_bonus,
        "insult": insult,
        "overtricks": overtricks,
        "undertricks": 0,
        "result": res,
    }


def duplicate_score(
    level: int,
    suit: str = "NT",
    doubled: int = 0,
    vulnerable: bool = False,
    tricks: int | None = None,
    result: int | None = None,
    passed_out: bool = False,
) -> int:
    """Return duplicate score for declaring side (negative if defeated)."""
    return duplicate_score_breakdown(
        level=level,
        suit=suit,
        doubled=doubled,
        vulnerable=vulnerable,
        tricks=tricks,
        result=result,
        passed_out=passed_out,
    )["total"]


def parse_contract(text: str) -> tuple[int, str, int]:
    """Parse shorthand like '4S', '3NTx', '6Hxx', 'Pass' -> (level, suit, doubled)."""
    cleaned = (text or "").strip().upper()
    if cleaned in ("P", "PASS", "PO", "PASSED", "PASSED OUT"):
        return 0, "NT", 0
    m = re.fullmatch(r"([1-7])\s*(NT|N|S|H|D|C|♠|♥|♦|♣)\s*(XX|X)?", cleaned)
    if not m:
        raise ValueError(f"Cannot parse contract {text!r} (expected e.g. 4S, 3NTx, 6Hxx, Pass)")
    level = int(m.group(1))
    suit = _normalize_suit(m.group(2))
    dbl_str = m.group(3) or ""
    doubled = 2 if dbl_str == "XX" else (1 if dbl_str == "X" else 0)
    return level, suit, doubled


def rubber_score(
    level: int,
    suit: str,
    doubled: int = 0,
    vulnerable: bool = False,
    tricks: int | None = None,
    result: int | None = None,
    honours: int = 0,
    *,
    honours_side: str = "declarer",
) -> dict[str, int]:
    """Return traditional Rubber Bridge below-the-line & above-the-line scores.

    ``honours`` may be 0, 100 (4 trump honours in one hand), or 150
    (all 5 trump honours in one hand, or all 4 aces in one hand at NT).
    Credit either ``"declarer"`` or ``"defenders"`` via ``honours_side``.
    Returns ``{"below": int, "above": int, "opponent_above": int, "result": int}``.
    """
    if honours not in (0, 100, 150):
        raise ValueError("honours must be 0, 100, or 150")
    if honours_side not in ("declarer", "defenders"):
        raise ValueError("honours_side must be declarer or defenders")
    if level == 0:
        if honours:
            raise ValueError("honours cannot be scored on a passed-out deal")
        return {"below": 0, "above": 0, "opponent_above": 0, "result": 0}
    norm_suit = _normalize_suit(suit)
    if norm_suit == "NT" and honours == 100:
        raise ValueError("four aces in one hand at notrump score 150 honours")
    if not (1 <= level <= 7):
        raise ValueError("level must be 1-7")
    if doubled not in (0, 1, 2):
        raise ValueError("doubled must be 0, 1, or 2")
    res = _resolve_result(level, tricks, result)
    declaring_honours = honours if honours_side == "declarer" else 0
    defending_honours = honours if honours_side == "defenders" else 0

    if res < 0:
        # Rubber Bridge penalties match standard undertrick schedule.
        pen = -duplicate_score(level, norm_suit, doubled, vulnerable, result=res)
        return {"below": 0, "above": declaring_honours, "opponent_above": pen + defending_honours, "result": res}

    base = (40 + 30 * (level - 1)) if norm_suit == "NT" else (int(SUITS[norm_suit]) * level)
    below = base * (1, 2, 4)[doubled]
    above = declaring_honours + (0, 50, 100)[doubled]
    if level == 6:
        above += 750 if vulnerable else 500
    elif level == 7:
        above += 1500 if vulnerable else 1000
    if res > 0:
        if doubled == 0:
            per = 30 if norm_suit in ("H", "S", "NT") else 20
            above += res * per
        elif doubled == 1:
            above += res * (200 if vulnerable else 100)
        else:
            above += res * (400 if vulnerable else 200)
    return {"below": below, "above": above, "opponent_above": defending_honours, "result": res}


def imps(diff: int) -> int:
    """Convert raw score difference into WBF/ACBL International Match Points."""
    if diff == 0:
        return 0
    sign = 1 if diff > 0 else -1
    d = abs(diff)
    return sign * sum(1 for bound in IMP_BOUNDS if d >= bound)


def butler_datum(scores: list[int]) -> int:
    """Trim one high and low at five tables; round the mean to tens, halves away from zero."""
    if not scores:
        return 0
    ordered = sorted(scores)
    trimmed = ordered[1:-1] if len(ordered) >= 5 else ordered
    total = sum(trimmed)
    count = len(trimmed)
    rounded = ((abs(total) + 5 * count) // (10 * count)) * 10
    return -rounded if total < 0 else rounded


def cross_imps(scores: list[int]) -> list[float]:
    """Compute average Cross-IMPs for each NS score against every other table."""
    n = len(scores)
    if n <= 1:
        return [0.0] * n
    out = []
    for i, s in enumerate(scores):
        total = sum(imps(s - o) for j, o in enumerate(scores) if j != i)
        out.append(round(total / (n - 1), 2))
    return out


def matchpoints(scores: list[int]) -> list[tuple[int, float | None]]:
    """Return ``(mp, percent)`` per NS score (2 per beat, 1 per tie, no percent without comparison)."""
    n = len(scores)
    if n == 0:
        return []
    if n == 1:
        return [(0, None)]
    top = 2 * (n - 1)
    out = []
    for i, s in enumerate(scores):
        mp = sum(2 if s > o else (1 if s == o else 0) for j, o in enumerate(scores) if j != i)
        out.append((mp, round(100.0 * mp / top, 1)))
    return out


def pair_standings(boards: list[dict]) -> list[dict]:
    """Aggregate ranked pair standings across all traveller entries.

    Returns rows sorted by matchpoint percentage descending, then total MP.
    """
    by_board: dict[int, list[dict]] = {}
    for row in boards:
        bnum = int(row.get("board", 1))
        by_board.setdefault(bnum, []).append(row)

    stats: dict[str, dict] = {}

    def ensure(pair: str) -> dict:
        if pair not in stats:
            stats[pair] = {"pair": pair, "boards": 0, "mp": 0, "max_mp": 0, "butler_imps": 0}
        return stats[pair]

    for _bnum, rows in by_board.items():
        ns_scores = [int(r.get("ns", 0)) for r in rows]
        mps = matchpoints(ns_scores)
        datum = butler_datum(ns_scores)
        top = 2 * max(0, len(rows) - 1)
        for row, (ns_mp, _pct) in zip(rows, mps):
            ns_pair = str(row.get("nsPair", "")).strip()
            ew_pair = str(row.get("ewPair", "")).strip()
            b_imp = imps(int(row.get("ns", 0)) - datum) if len(rows) > 1 else 0
            if ns_pair:
                st = ensure(ns_pair)
                st["boards"] += 1
                st["mp"] += ns_mp
                st["max_mp"] += top
                st["butler_imps"] += b_imp
            if ew_pair:
                st = ensure(ew_pair)
                st["boards"] += 1
                st["mp"] += (top - ns_mp)
                st["max_mp"] += top
                st["butler_imps"] -= b_imp

    standings = []
    for st in stats.values():
        pct = round(100.0 * st["mp"] / st["max_mp"], 1) if st["max_mp"] > 0 else None
        standings.append({
            "pair": st["pair"],
            "boards": st["boards"],
            "mp": st["mp"],
            "max_mp": st["max_mp"],
            "pct": pct,
            "butler_imps": st["butler_imps"],
        })
    standings.sort(key=lambda r: (r["pct"] is None, -(r["pct"] or 0), -r["mp"], r["pair"]))
    return standings


def _suit_ltc(cards: str) -> int:
    """Standard Losing Trick Count for one suit (top 3 cards: A, K, Q)."""
    length = len(cards)
    if length == 0:
        return 0
    top = min(3, length)
    losers = top
    if "A" in cards:
        losers -= 1
    if "K" in cards and length >= 2:
        losers -= 1
    if "Q" in cards and length >= 3:
        losers -= 1
    return max(0, losers)


def evaluate_hand(spades: str, hearts: str, diamonds: str, clubs: str, system: str = "Acol") -> dict:
    """Evaluate a bridge hand: HCP, distribution, shape, LTC, and opening suggestion.

    Accepts suit strings like ``"AKJ4"``, ``"Q92"``, ``"T85"``, ``"763"``.
    """
    valid = set("AKQJT98765432")
    cleaned = {}
    for name, raw in (("S", spades), ("H", hearts), ("D", diamonds), ("C", clubs)):
        s = (raw or "").strip().upper().replace("10", "T")
        if any(c not in valid for c in s):
            raise ValueError(f"Invalid card in {name} suit: {raw!r} (use AKQJT98765432 or 10)")
        if len(set(s)) != len(s):
            raise ValueError(f"Duplicate card in {name} suit: {raw!r}")
        cleaned[name] = s

    total_cards = sum(len(v) for v in cleaned.values())
    if total_cards != 13:
        raise ValueError(f"A hand must contain exactly 13 cards (got {total_cards})")
    hcp = sum(HCP_VALUES.get(c, 0) for s in cleaned.values() for c in s)
    lengths = [len(cleaned["S"]), len(cleaned["H"]), len(cleaned["D"]), len(cleaned["C"])]
    sorted_lens = sorted(lengths, reverse=True)
    balanced = sorted_lens in ([4, 3, 3, 3], [4, 4, 3, 2], [5, 3, 3, 2])
    length_pts = sum(max(0, n - 4) for n in lengths)
    shortage_pts = sum(3 if n == 0 else (2 if n == 1 else (1 if n == 2 else 0)) for n in lengths)
    ltc = sum(_suit_ltc(v) for v in cleaned.values())

    # Helpful classical Acol / SAYC opening bid guidance.
    sys_low = (system or "Acol").lower()
    is_acol = "acol" in sys_low
    s_len, h_len, d_len, c_len = lengths
    if hcp >= 23 or (hcp == 22 and (not is_acol or not balanced)):
        suggestion = "2C (Strong artificial / game-forcing)"
    elif balanced and (20 <= hcp <= 22):
        suggestion = "2NT (20–22 balanced)" if is_acol else "2NT (20–21 balanced)"
    elif is_acol and balanced and (12 <= hcp <= 14):
        suggestion = "1NT (Acol 12–14 weak NT)"
    elif (not is_acol) and balanced and (15 <= hcp <= 17):
        suggestion = "1NT (SAYC 15–17 strong NT)"
    elif hcp >= 12 or (hcp + length_pts >= 13 and hcp >= 10):
        min_maj = 4 if is_acol else 5
        if s_len >= min_maj and s_len >= h_len and s_len >= d_len and s_len >= c_len:
            suggestion = "1S"
        elif h_len >= min_maj and h_len >= d_len and h_len >= c_len:
            suggestion = "1H"
        elif d_len > c_len or (d_len == c_len and d_len >= 4):
            suggestion = "1D"
        else:
            suggestion = "1C"
    elif 6 <= hcp <= 10:
        if s_len >= 7:
            suggestion = "3S (Pre-empt)"
        elif h_len >= 7:
            suggestion = "3H (Pre-empt)"
        elif d_len >= 7:
            suggestion = "3D (Pre-empt)"
        elif c_len >= 7:
            suggestion = "3C (Pre-empt)"
        elif s_len == 6:
            suggestion = "2S (Weak Two)"
        elif h_len == 6:
            suggestion = "2H (Weak Two)"
        elif d_len == 6:
            suggestion = "2D (Weak Two)"
        else:
            suggestion = "Pass"
    else:
        suggestion = "Pass"

    return {
        "cards": total_cards,
        "hcp": hcp,
        "length_points": length_pts,
        "total_points_length": hcp + length_pts,
        "shortage_points": shortage_pts,
        "ltc": ltc,
        "shape": "-".join(str(n) for n in lengths),
        "balanced": balanced,
        "suggestion": suggestion,
    }
