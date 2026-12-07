import unittest

from src.ipl_predictor.five_match import FiveMatchRule, replay


class FiveMatchTests(unittest.TestCase):
    def test_empty_and_incomplete_history(self):
        rule = FiveMatchRule()
        rule.record("A", "B", None)
        self.assertEqual(rule.forecast("A", "B")["probabilities"]["A"], .5)
        rule.record("A", "C", "A")
        result = rule.forecast("A", "B")
        self.assertEqual(result["probabilities"], {"A": .65, "B": .35})
        self.assertEqual(result["head_to_head"]["played"]["A"], 0)

    def test_equal_elo_and_all_three_bonuses(self):
        rule = FiveMatchRule()
        self.assertEqual(rule.forecast("A","B")["elo"]["points"], {"A":0,"B":0})
        rule.record("A","B","A")
        result = rule.forecast("A","B")
        self.assertEqual(result["elo"]["ratings"], {"A":1510,"B":1490})
        self.assertEqual(result["elo"]["points"], {"A":10,"B":-10})
        self.assertEqual(result["probabilities"], {"A":.70,"B":.30})
        self.assertEqual(result, rule.forecast("B","A"))

    def test_windows_stack_cancel_and_reverse(self):
        rule = FiveMatchRule()
        for winner in "BBBAAAB":
            rule.record("B", "A", winner)
        result = rule.forecast("A", "B")
        self.assertEqual(result["head_to_head"]["wins"], {"A": 3, "B": 2})
        self.assertEqual(result["elo"]["points"]["B"], 10)
        self.assertEqual(result["probabilities"], {"A": .5, "B": .5})
        self.assertEqual(result, rule.forecast("B", "A"))
        for _ in range(5):
            rule.record("A", "C", "C")
            rule.record("B", "C", "B")
        result = rule.forecast("A", "B")
        self.assertEqual(result["form"]["points"]["A"], -5)
        self.assertEqual(result["head_to_head"]["points"]["A"], 5)
        self.assertEqual(result["probabilities"]["A"], .4)

    def test_equal_recent_form(self):
        rule = FiveMatchRule()
        rule.record("A", "B", "B")
        for winner in "AACCC":
            rule.record("A", "C", winner)
        for winner in "BBCCC":
            rule.record("B", "C", winner)
        self.assertEqual(rule.forecast("A", "B")["probabilities"]["B"], .65)

    def test_same_day_elo_uses_opening_ratings(self):
        rule, _ = replay([("2025-01-01", "A", "B", "A", None),
                          ("2025-01-01", "A", "C", "A", None)])
        self.assertEqual(rule.forecast("A","B")["elo"]["ratings"], {"A":1520,"B":1490})
        self.assertEqual(rule.forecast("B","C")["elo"]["points"], {"B":0,"C":0})

    def test_same_day_results_are_withheld(self):
        _, scores = replay([("2025-01-01", "A", "B", "A", None)] * 2 +
                           [("2025-01-02", "A", "B", "A", None)])
        self.assertEqual(scores["2025"]["ties"], 2)
        self.assertEqual(scores["2025"]["correct"], 1)
