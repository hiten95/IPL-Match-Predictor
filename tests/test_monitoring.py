import unittest
from unittest.mock import patch

from src.ipl_predictor.monitoring import NAMES, compare, distance, historical


class MonitoringTests(unittest.TestCase):
    def test_distance_and_ties(self):
        self.assertEqual(distance([0,0,1], [0,1,0]), 0)
        self.assertEqual(distance([0,0], [1,1]), 1)

    def test_thresholds(self):
        x = [0]*len(NAMES)
        y = [1]*len(NAMES)
        self.assertEqual(compare([x]*30,[y]*29,2027)["status"],"Collect more matches")
        self.assertEqual(compare([x]*30,[y]*30,2027)["status"],"Review retraining")
        self.assertEqual(compare([x]*30,[x]*30,2027,1)["status"],"Check data quality")
        self.assertEqual(compare([x]*30,[x]*30+[[float("nan")]+x[1:],[],[2]*len(x)],2027)["rejected"],3)
        self.assertEqual(compare([],[],2027)["features"],[])

    def test_window_and_pages(self):
        from app import create_app
        x = [0]*len(NAMES)
        r = historical([(y,x,0) for y in range(2010,2028)])["2026"]
        self.assertEqual((r["reference"],r["current"]), (3,1))
        with patch('app.load_toss', return_value=(None, {})):
            client = create_app().test_client()
        for year in range(2019,2027):
            self.assertIn(f"Compare {year} ".encode(),client.get(f"/monitoring?year={year}").data)
        with patch("app.season.published",return_value={"snapshot":{"monitoring":compare([x]*30,[x],2027)}}):
            self.assertIn(b"Collect more matches",client.get("/monitoring").data)

