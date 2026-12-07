import unittest
from src.ipl_predictor.backtest import forecasts


class TemporalTests(unittest.TestCase):
    def test_predictions_do_not_depend_on_current_or_future_results(self):
        rows = [(f"{year}-04-{day:02}", "A", "B", winner, year)
                for year in (2020,2021,2022)
                for day,winner in [(1,"A"),(2,"A"),(3,"B"),(4,"B")]]
        original = list(forecasts(rows))
        for i in range(4,len(rows)):
            changed = rows[:i] + [(d,a,b,b if w==a else a,s) for d,a,b,w,s in rows[i:]]
            prefix = i-4+1
            self.assertEqual([p for _,p,_ in original[:prefix]],
                             [p for _,p,_ in list(forecasts(changed))[:prefix]])
