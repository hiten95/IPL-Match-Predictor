"""Evaluate pre-match Elo forecasts without using same-day outcomes."""
from collections import defaultdict
from contextlib import closing
from itertools import groupby
import sqlite3

from .dataset import DATABASE


class Ratings:
    def __init__(self, k=20):
        self.k = k
        self.values = {}

    def rating(self, team):
        return self.values.get(team, 1500.0)

    def probability(self, a, b):
        return 1 / (1 + 10 ** ((self.rating(b) - self.rating(a)) / 400))

    def update_day(self, games):
        changes = defaultdict(float)
        for a, b, winner in games:
            if winner not in (a, b):
                continue
            delta = self.k * (int(winner == a) - self.probability(a, b))
            changes[a] += delta
            changes[b] -= delta
        for team, delta in changes.items():
            self.values[team] = self.rating(team) + delta


def forecasts(rows, k=20):
    ratings = Ratings(k)
    for _, day in groupby(rows, key=lambda row: row[0]):
        games = list(day)
        for _, a, b, winner, split in games:
            yield split, ratings.probability(a, b), int(winner == a)
        ratings.update_day((a, b, winner) for _, a, b, winner, _ in games)


def main():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""
            SELECT match_date, team_a, team_b, Winner, split FROM season_split
            WHERE split IN ('train','validation') ORDER BY match_date, match_id
        """)
        errors = [(p-y)**2 for split, p, y in forecasts(rows) if split == "validation"]
    print(f"2025 Elo Brier score: {sum(errors)/len(errors):.5f} over {len(errors)} matches")


if __name__ == "__main__":
    main()
