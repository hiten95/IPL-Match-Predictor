"""Evaluate the frozen form model, then build a next-fixture snapshot."""
from collections import defaultdict, deque
from contextlib import closing
from dataclasses import dataclass
from itertools import groupby
import sqlite3

from .dataset import DATABASE
from .form import features, fit, probability
from .five_match import FiveMatchRule, replay


@dataclass
class Snapshot:
    weight: float
    form: dict
    cutoff: str
    test_count: int
    brier: float
    strength: dict
    strength_scores: dict
    recent: dict
    rule: FiveMatchRule
    rule_scores: dict

    def strength_prediction(self, a, b):
        return self.strength[a] / (self.strength[a] + self.strength[b])

    def predict(self, a, b):
        if a == b or a not in self.form or b not in self.form:
            raise ValueError("Choose two different IPL teams.")
        return probability(self.weight, (self.form[a] - self.form[b]) / 5)


def load(updates=()):
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""SELECT match_date, team_a, team_b, Winner, split
            FROM season_split ORDER BY match_date, match_id""").fetchall()
    samples = list(features(rows))
    historical_weight = fit([(x,y) for split,x,y in samples if split == "train"])
    errors = [(probability(historical_weight,x)-y)**2 for split,x,y in samples if split == "test"]
    weight = fit([(x,y) for _,x,y in samples])
    rows.extend(updates)
    history = defaultdict(lambda: deque(maxlen=5))
    recent = defaultdict(lambda: deque(maxlen=5))
    for date,a,b,winner,_ in rows:
        for team, opponent in ((a,b), (b,a)):
            recent[team].appendleft((date, opponent, "Win" if winner == team else "Loss"))
        history[a].append(int(winner == a))
        history[b].append(int(winner == b))
    form = {t: sum(last) + .5*(5-len(last)) for t,last in history.items()}
    records = defaultdict(lambda: deque(maxlen=20))
    def odds(team):
        games = records[team]
        wins = sum(games)
        return (wins + 10) / (len(games) - wins + 10)
    losses = defaultdict(list)
    for _, games in groupby(rows, key=lambda r: r[0]):
        games = list(games)
        for _, a, b, winner, split in games:
            p = odds(a) / (odds(a) + odds(b))
            losses[split].append((p - int(a == winner))**2)
        for _, a, b, winner, _ in games:
            records[a].append(int(a == winner))
            records[b].append(int(b == winner))
    rule, rule_scores = replay(rows)
    return Snapshot(weight, form, rows[-1][0], len(errors), sum(errors)/len(errors),
                    {team: odds(team) for team in records},
                    {s: sum(v)/len(v) for s,v in losses.items()}, dict(recent), rule, rule_scores)


if __name__ == "__main__":
    model = load()
    print(f"2026 Brier score {model.brier:.5f} on {model.test_count} matches; even chance 0.25000")
    print(f"Next-fixture form through {model.cutoff}, covering {len(model.form)} teams")
