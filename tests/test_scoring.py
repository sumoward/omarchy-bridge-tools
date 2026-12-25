import sys
import unittest

sys.path.insert(0, "src")

from omarchy_bridge_tools.scoring import (
    board_info,
    butler_datum,
    cross_imps,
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


class TestDuplicateScoring(unittest.TestCase):
    def test_known_duplicate_contracts(self):
        cases = [
            ((3, "NT"), {}, 400),
            ((3, "NT"), {"vulnerable": True}, 600),
            ((4, "S"), {"vulnerable": True, "result": 1}, 650),
            ((2, "H"), {"doubled": 1}, 470),
            ((6, "S"), {"vulnerable": True}, 1430),
            ((7, "NT"), {"vulnerable": True}, 2220),
            ((1, "NT"), {"doubled": 2, "vulnerable": True, "result": 1}, 1160),
            ((4, "S"), {"doubled": 1, "result": -3}, -500),
            ((4, "S"), {"doubled": 1, "result": -4}, -800),
            ((4, "S"), {"doubled": 1, "result": -5}, -1100),
            ((4, "S"), {"doubled": 1, "vulnerable": True, "result": -2}, -500),
            ((4, "S"), {"doubled": 2, "vulnerable": True, "result": -2}, -1000),
            ((1, "C"), {"result": 2}, 110),
            ((2, "D"), {"result": 1}, 110),
            ((5, "C"), {"vulnerable": True}, 600),
            ((4, "H"), {"result": -1, "vulnerable": True}, -100),
            ((1, "NT"), {"doubled": 1, "result": 1}, 280),
            ((6, "NT"), {}, 990),
        ]
        for args, kwargs, expected in cases:
            self.assertEqual(duplicate_score(*args, **kwargs), expected, (args, kwargs))

    def test_tricks_argument_takes_effect_without_result_none(self):
        # Regression test: previously default result=0 silently overrode tricks!
        self.assertEqual(duplicate_score(4, "S", tricks=9), -50)
        self.assertEqual(duplicate_score(4, "S", tricks=10), 420)
        self.assertEqual(duplicate_score(4, "S", vulnerable=True, tricks=11), 650)

    def test_passed_out_and_validation(self):
        self.assertEqual(duplicate_score(0, "NT"), 0)
        self.assertEqual(duplicate_score(4, "S", passed_out=True), 0)
        with self.assertRaises(ValueError):
            duplicate_score(4, "S", tricks=14)
        with self.assertRaises(ValueError):
            duplicate_score(4, "S", tricks=-1)
        with self.assertRaises(ValueError):
            duplicate_score(4, "S", result=5)

    def test_breakdown_and_parse_contract(self):
        bd = duplicate_score_breakdown(6, "H", doubled=1, vulnerable=True, tricks=12)
        self.assertEqual(bd["trick_score"], 360)
        self.assertEqual(bd["game_or_partscore"], 500)
        self.assertEqual(bd["slam_bonus"], 750)
        self.assertEqual(bd["insult"], 50)
        self.assertEqual(bd["total"], 1660)
        self.assertEqual(parse_contract("3NTx"), (3, "NT", 1))
        self.assertEqual(parse_contract("6♠xx"), (6, "S", 2))
        self.assertEqual(parse_contract("Pass"), (0, "NT", 0))


class TestBoardCycleAndImps(unittest.TestCase):
    def test_official_16_board_cycle(self):
        expected = [
            (1, "N", "None"), (2, "E", "NS"), (3, "S", "EW"), (4, "W", "Both"),
            (5, "N", "NS"), (6, "E", "EW"), (7, "S", "Both"), (8, "W", "None"),
            (16, "W", "EW"), (17, "N", "None"),
        ]
        for bnum, dealer, vul in expected:
            info = board_info(bnum)
            self.assertEqual((info["dealer"], info["vul"]), (dealer, vul))
        self.assertTrue(is_vulnerable(2, "N"))
        self.assertFalse(is_vulnerable(2, "E"))
        self.assertTrue(is_vulnerable(3, "W"))

    def test_imps_butler_cross_imps_and_matchpoints(self):
        self.assertEqual(imps(0), 0)
        self.assertEqual(imps(10), 0)
        self.assertEqual(imps(20), 1)
        self.assertEqual(imps(430), 10)
        self.assertEqual(imps(-90), -3)
        self.assertEqual(imps(4500), 24)
        self.assertEqual(butler_datum([420, 420, 450, 170, -50]), 340)
        self.assertEqual(len(cross_imps([420, 420, -50])), 3)
        self.assertEqual(matchpoints([420, 420, 170, -50]), [(5, 83.3), (5, 83.3), (2, 33.3), (0, 0.0)])

    def test_pair_standings_ranked_by_percent(self):
        boards = [
            {"board": 1, "nsPair": "1", "ewPair": "2", "ns": 420},
            {"board": 1, "nsPair": "3", "ewPair": "4", "ns": 170},
        ]
        ranked = pair_standings(boards)
        self.assertEqual(ranked[0]["pct"], 100.0)
        self.assertEqual({ranked[0]["pair"], ranked[1]["pair"]}, {"1", "4"})

    def test_uncompared_traveller_board_does_not_count_toward_percentage(self):
        self.assertEqual(matchpoints([]), [])
        self.assertEqual(matchpoints([420]), [(0, None)])
        self.assertEqual(pair_standings([]), [])
        boards = [
            {"board": 1, "nsPair": "1", "ewPair": "2", "ns": 420},
            {"board": 1, "nsPair": "3", "ewPair": "4", "ns": 170},
            {"board": 2, "nsPair": "1", "ewPair": "5", "ns": -50},
        ]
        ranked = pair_standings(boards)
        self.assertEqual(ranked[-1]["pair"], "5")
        self.assertIsNone(ranked[-1]["pct"])
        pair_one = next(row for row in ranked if row["pair"] == "1")
        self.assertEqual((pair_one["boards"], pair_one["max_mp"], pair_one["pct"]), (2, 2, 100.0))

    def test_butler_rounds_half_away_from_zero(self):
        for scores, expected in [
            ([], 0), ([10, 40], 30), ([-10, -40], -30), ([-20, 30], 10),
            ([-30, 20], -10), ([-10, 10], 0), ([10, 10, 40, 40], 30),
            ([-90, 10, 10, 30, 50, 90], 30),
        ]:
            with self.subTest(scores=scores):
                self.assertEqual(butler_datum(scores), expected)


class TestRubberAndHandEvaluator(unittest.TestCase):
    def test_rubber_score(self):
        res = rubber_score(4, "S", result=1, honours=100)
        self.assertEqual(res["below"], 120)
        self.assertEqual(res["above"], 130)
        down = rubber_score(3, "NT", doubled=1, vulnerable=True, result=-2, honours=150)
        self.assertEqual(down["below"], 0)
        self.assertEqual(down["above"], 150)
        self.assertEqual(down["opponent_above"], 500)

    def test_rubber_honours_either_side_and_strain(self):
        defenders = rubber_score(3, "NT", result=0, honours=150, honours_side="defenders")
        self.assertEqual(defenders, {"below": 100, "above": 0, "opponent_above": 150, "result": 0})
        down = rubber_score(4, "S", result=-1, honours=100, honours_side="defenders")
        self.assertEqual(down["opponent_above"], 150)
        self.assertEqual(rubber_score(2, "H", honours=150)["above"], 150)
        self.assertEqual(rubber_score(0, "NT")["above"], 0)
        with self.assertRaisesRegex(ValueError, "score 150"):
            rubber_score(3, "NT", honours=100)
        with self.assertRaisesRegex(ValueError, "declarer or defenders"):
            rubber_score(3, "NT", honours_side="unknown")
        with self.assertRaisesRegex(ValueError, "passed-out"):
            rubber_score(0, "NT", honours=150)

    def test_hand_evaluator(self):
        ev = evaluate_hand("AKJ4", "Q92", "T85", "K73", system="Acol")
        self.assertEqual(ev["cards"], 13)
        self.assertEqual(ev["hcp"], 13)
        self.assertEqual(ev["shape"], "4-3-3-3")
        self.assertTrue(ev["balanced"])
        self.assertIn("1NT", ev["suggestion"])
        sayc = evaluate_hand("AKJ4", "Q92", "T85", "K73", system="SAYC")
        self.assertEqual(sayc["suggestion"], "1C")

    def test_sayc_strong_hand_notrump_boundaries(self):
        for clubs, points, opening in [("973", 19, "1C"), ("J73", 20, "2NT"),
                                        ("Q73", 21, "2NT"), ("K73", 22, "2C")]:
            with self.subTest(points=points):
                result = evaluate_hand("AKQ4", "AK2", "K85", clubs, system="SAYC")
                self.assertEqual(result["hcp"], points)
                self.assertEqual(result["suggestion"].split()[0], opening)
        self.assertTrue(evaluate_hand("AKQ4", "AK2", "K85", "K73")["suggestion"].startswith("2NT"))

    def test_hand_requires_thirteen_valid_distinct_cards(self):
        self.assertEqual(evaluate_hand("AKJ4", "Q92", "1085", "K73")["cards"], 13)
        for hand, message in [
            (("AKJ?", "Q92", "T85", "K73"), "Invalid card in S suit"),
            (("AAJ4", "Q92", "T85", "K73"), "Duplicate card in S suit"),
            (("AKJ4", "Q92", "T108", "K73"), "Duplicate card in D suit"),
            (("AKJ4", "Q92", "T85", "K7"), "exactly 13 cards"),
            (("AKJ43", "Q92", "T85", "K73"), "exactly 13 cards"),
            (("", "", "", ""), "exactly 13 cards"),
        ]:
            with self.subTest(hand=hand), self.assertRaisesRegex(ValueError, message):
                evaluate_hand(*hand)


if __name__ == "__main__":
    unittest.main()
