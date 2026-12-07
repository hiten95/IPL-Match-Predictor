"""Evaluate pre-match Elo forecasts without using same-day outcomes."""
from collections import defaultdict
from contextlib import closing
from itertools import groupby
import sqlite3

from .dataset import DATABASE


def forecasts(rows, k=20):
    ratings = defaultdict(lambda: 1500.0)
    for _, day in groupby(rows, key=lambda row: row[0]):
        changes = defaultdict(float)
        for _, a, b, winner, split in day:
            p = 1 / (1 + 10 ** ((ratings[b] - ratings[a]) / 400))
            y = int(winner == a)
            yield split, p, y
            delta = k * (y - p)
            changes[a] += delta
            changes[b] -= delta
        for team, delta in changes.items():
            ratings[team] += delta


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
