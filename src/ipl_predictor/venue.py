"""Test adding a stadium-history adjustment to the fitted recent-form forecast."""
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import groupby

from .dataset import DATABASE
from .form import features, fit, probability


def venue_gaps(rows):
    played, won = Counter(), Counter()
    for _, games in groupby(rows, key=lambda r: r[0]):
        games = list(games)
        for _, a, b, _, _, ground in games:
            def rate(team):
                key = team, ground
                return (won[key] + 2) / (played[key] + 4)
            yield rate(a) - rate(b)
        for _, a, b, winner, _, ground in games:
            played[a, ground] += 1
            played[b, ground] += 1
            won[winner, ground] += 1


def main():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""SELECT match_date, team_a, team_b, Winner, split, venue
            FROM season_split WHERE split IN ('train','validation')
            ORDER BY match_date, match_id""").fetchall()
    data = [(s,x,v,y) for (s,x,y), v in zip(features(r[:5] for r in rows), venue_gaps(rows), strict=True)]
    train = [(x,v,y) for s,x,v,y in data if s == "train"]
    valid = [(x,v,y) for s,x,v,y in data if s == "validation"]
    w = fit([(x,y) for x,v,y in train])
    # Fit a single regularized venue coefficient while holding form fixed.
    beta = 0.0
    for _ in range(30):
        grad, curvature = beta, 1.0
        for x,v,y in train:
            p = probability(1, w*x + beta*v)
            grad += v*(p-y)
            curvature += v*v*p*(1-p)
        step = grad / curvature
        beta -= step
        if abs(step) < 1e-9:
            break
    for label, b in [("Form", 0), ("Form + venue", beta)]:
        score = sum((probability(1, w*x+b*v)-y)**2 for x,v,y in valid)/len(valid)
        print(f"{label}: {score:.5f} on {len(valid)} validation matches")


if __name__ == "__main__":
    main()
