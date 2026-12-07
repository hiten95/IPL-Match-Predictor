"""Start at 50%, then apply recent form, head-to-head and Elo adjustments."""
from collections import defaultdict, deque
from itertools import groupby

from .elo import Ratings


class FiveMatchRule:
    def __init__(self):
        self.recent = defaultdict(lambda: deque(maxlen=5))
        self.meetings = defaultdict(lambda: deque(maxlen=5))
        self.elo = Ratings()

    def record(self, a, b, winner):
        self.record_day([(a, b, winner)])

    def record_day(self, games):
        decided = [(a,b,w) for a,b,w in games if w in (a,b)]
        self.elo.update_day(decided)
        for a, b, winner in decided:
            self.recent[a].append(winner)
            self.recent[b].append(winner)
            self.meetings[tuple(sorted((a, b)))].append(winner)

    def forecast(self, a, b):
        if a == b:
            raise ValueError("Choose two different teams.")
        meetings = self.meetings.get(tuple(sorted((a, b))), ())

        def compare(first, second):
            left, right = first.count(a), second.count(b)
            change = 5 * ((left > right) - (left < right))
            return {
                "wins": {a: left, b: right},
                "played": {a: len(first), b: len(second)},
                "points": {a: change, b: -change},
            }

        form = compare(self.recent.get(a, ()), self.recent.get(b, ()))
        head = compare(meetings, meetings)
        left, right = self.elo.rating(a), self.elo.rating(b)
        bonus = 10 * ((left > right) - (left < right))
        percent = 50 + form["points"][a] + head["points"][a] + bonus
        return {
            "form": form,
            "head_to_head": head,
            "elo": {"ratings": {a: left, b: right}, "points": {a: bonus, b: -bonus}},
            "probabilities": {a: percent / 100, b: (100 - percent) / 100},
        }


def replay(rows):
    """Score before adding any results from the same match day."""
    rule = FiveMatchRule()
    years = defaultdict(list)
    for date, day in groupby(rows, key=lambda row: row[0]):
        games = list(day)
        for _, a, b, winner, _ in games:
            if winner in (a, b):
                p = rule.forecast(a, b)["probabilities"][a]
                years[date[:4]].append((p, int(winner == a)))
        rule.record_day((a,b,winner) for _,a,b,winner,_ in games)
    scores = {}
    for year, games in years.items():
        ties = sum(p == .5 for p, _ in games)
        correct = sum((p > .5) == result for p, result in games if p != .5)
        scores[year] = dict(matches=len(games), ties=ties, correct=correct,
                            accuracy=(correct + ties / 2) / len(games),
                            brier=sum((p-y)**2 for p,y in games) / len(games))
    return rule, scores
