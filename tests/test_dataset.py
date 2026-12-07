import sqlite3
import unittest
from src.ipl_predictor.dataset import DATABASE


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)
        self.addCleanup(self.db.close)

    def test_season_split(self):
        rows = self.db.execute("SELECT match_id, match_date, split, Winner FROM season_split").fetchall()
        self.assertEqual(len(rows), len({r[0] for r in rows}))
        for _, date, split, winner in rows:
            self.assertTrue(winner)
            year = int(date[:4])
            self.assertIn(year, range(2008, 2027))
            self.assertEqual(split, "train" if year <= 2024 else "validation" if year == 2025 else "test")
        self.assertEqual(dict(self.db.execute("SELECT split, count(*) FROM season_split GROUP BY split")),
                         {"train": 906, "validation": 71, "test": 73})

    def test_match_snapshot(self):
        self.assertEqual(self.db.execute(
            "SELECT count(*), count(Winner), sum(venue_group='Other venue'), sum(venue='Other venue') FROM matches"
        ).fetchone(), (1058, 1050, 208, 0))
