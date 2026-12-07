import unittest
from src.ipl_predictor.form import features, fit, probability


class FormTests(unittest.TestCase):
    def test_only_previous_dates_and_last_five(self):
        games = [(str(day), "A", "B", "B" if day == 1 else "A", "train")
                 for day in range(1, 8)]
        games.append(("7", "A", "B", "B", "validation"))
        gaps = [x for _, x, _ in features(games)]
        self.assertEqual(gaps[0], 0)
        self.assertAlmostEqual(gaps[1], -0.2)
        self.assertEqual(gaps[-2:], [1, 1])

    def test_team_order_symmetry(self):
        w = fit([(1,1), (-1,0)])
        self.assertGreater(w, 0)
        self.assertAlmostEqual(probability(w,.4) + probability(w,-.4), 1)
