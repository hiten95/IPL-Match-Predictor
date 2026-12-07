import unittest
from src.ipl_predictor.elo import forecasts


class EloTests(unittest.TestCase):
    def test_only_prior_days_change_ratings(self):
        rows = [("1","A","B","A","train"), ("1","A","C","A","train"),
                ("2","A","B","B","validation"), ("2","B","A","B","validation")]
        probs = [p for _, p, _ in forecasts(rows)]
        self.assertEqual(probs[:2], [0.5, 0.5])
        self.assertAlmostEqual(probs[2], 1 / (1 + 10**(-30/400)))
        self.assertAlmostEqual(probs[2] + probs[3], 1)
