"""Compare identical form forecasts before and after the toss."""
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3

from .dataset import DATABASE
from .form import features, fit, probability


def samples(rows):
    base = [(date, a, b, winner, int(date[:4]))
            for date, a, b, winner, _, _ in rows]
    for (year, diff, result), (_, a, b, _, toss, decision) in zip(features(base), rows):
        if toss not in (a, b) or decision not in ("bat", "field"):
            raise ValueError("Invalid toss record")
        yield year, diff, result, 1 if toss == a else -1, decision


def adjustment(rows, weight, decision, weights):
    """Estimate the toss winner's log-odds adjustment with an L2 penalty."""
    value = 0.0
    for _ in range(25):
        gradient, curvature = value, 1.0
        for (_, diff, result, sign, choice), w in zip(rows,weights,strict=True):
            if choice != decision:
                continue
            p = probability(1, weight * diff + sign * value)
            gradient += w * sign * (p - result)
            curvature += w * p * (1 - p)
        step = gradient / curvature
        value -= step
        if abs(step) < 1e-10:
            break
    return value


@dataclass
class TossModel:
    weight: float
    offsets: dict

    def predict(self, diff, sign, choice):
        return probability(1, self.weight * diff + sign * self.offsets[choice])

    def forecast(self, a, b, form, toss):
        if toss == "unknown":
            return None
        if toss not in ("a_bat", "a_field", "b_bat", "b_field"):
            raise ValueError("Use unknown, a_bat, a_field, b_bat or b_field for toss.")
        side, choice = toss.split("_")
        sign = 1 if side == "a" else -1
        p = self.predict((form[a] - form[b]) / 5, sign, choice)
        return dict(winner=a if sign == 1 else b, decision=choice,
                    probabilities={a: p, b: 1 - p})


def train(rows, weights=None):
    weights = [1.] * len(rows) if weights is None else weights
    weight = fit([(diff, result) for _, diff, result, _, _ in rows], weights)
    return TossModel(weight, {choice: adjustment(rows, weight, choice, weights)
                              for choice in ("bat", "field")})


def scores(pairs):
    n = len(pairs)
    if not n:
        raise ValueError("No evaluation matches")
    return dict(matches=n, ties=sum(p == .5 for p, _ in pairs),
                accuracy=sum(.5 if p == .5 else int((p > .5) == result)
                             for p, result in pairs) / n,
                brier=sum((p-result)**2 for p, result in pairs) / n)


def evaluate(rows):
    validation = [[], []]
    seasons = {}
    for year in range(2019, 2027):
        # Match the app's frozen 2008–24 coefficient for both 2026 forecasts.
        model = train([r for r in rows if r[0] < min(year, 2025)])
        before, after = [], []
        for season, diff, result, sign, choice in rows:
            if season == year:
                before.append((probability(model.weight, diff), result))
                after.append((model.predict(diff, sign, choice), result))
        seasons[str(year)] = dict(before=scores(before), after=scores(after))
        if year < 2026:
            validation[0].extend(before)
            validation[1].extend(after)
    return model, dict(validation=dict(before=scores(validation[0]), after=scores(validation[1])),
                       seasons=seasons)


def load():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""SELECT match_date, team_a, team_b, Winner,
                                    toss_winner, toss_decision
                             FROM season_split ORDER BY match_date, match_id""").fetchall()
    training = list(samples(rows))
    _, report = evaluate(training)
    return train(training), report


if __name__ == "__main__":
    model, report = load()
    print(json.dumps(dict(offsets=model.offsets, **report), indent=2))
