import unittest
from src.ipl_predictor.venue import venue_gaps


class VenueTests(unittest.TestCase):
    def test_only_prior_dates_at_same_ground(self):
        games = [(day, "A", "B", "A", "train", ground)
                 for day,ground in [(1,"X"), (1,"X"), (2,"Y"), (2,"X")]]
        gaps = list(venue_gaps(games))
        self.assertEqual(gaps[:3], [0, 0, 0])
        self.assertAlmostEqual(gaps[3], 1/3)
