"""Chronological last-five form experiment on the current-team dataset."""
from collections import defaultdict, deque
from contextlib import closing
from itertools import groupby
from math import exp
import sqlite3

from .dataset import DATABASE


def features(rows):
    history = defaultdict(lambda: deque(maxlen=5))
    def form(team):
        last = history[team]
        return (sum(last) + 0.5 * (5 - len(last))) / 5

    for _, games in groupby(rows, key=lambda row: row[0]):
        games = list(games)
        for _, a, b, winner, split in games:
            yield split, form(a) - form(b), int(winner == a)
        for _, a, b, winner, _ in games:
            history[a].append(int(winner == a))
            history[b].append(int(winner == b))


def probability(weight, difference):
    return 1 / (1 + exp(-weight * difference))


def fit(samples, weights=None):
    samples = list(samples)
    weights = [1.] * len(samples) if weights is None else weights
    # One-coefficient logistic regression, zero intercept for team symmetry.
    weight = 0.0
    for _ in range(30):
        grad, curvature = weight, 1.0  # L2 penalty
        for (x, y), w in zip(samples, weights, strict=True):
            p = probability(weight, x)
            grad += w * x * (p - y)
            curvature += w * x*x*p*(1-p)
        step = grad / curvature
        weight -= step
        if abs(step) < 1e-9:
            break
    return weight


def main():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        samples = list(features(db.execute("""
            SELECT match_date, team_a, team_b, Winner, split FROM season_split
            WHERE split IN ('train','validation') ORDER BY match_date, match_id
        """)))
    train = [(x,y) for split,x,y in samples if split == "train"]
    valid = [(x,y) for split,x,y in samples if split == "validation"]
    weight = fit(train)
    score = sum((probability(weight,x)-y)**2 for x,y in valid) / len(valid)
    print(f"Train {len(train)}, validation {len(valid)}, weight {weight:.5f}")
    print(f"2025 Brier score: recent form {score:.5f}, even chance 0.25000")


if __name__ == "__main__":
    main()
