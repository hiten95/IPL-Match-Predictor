"""Descriptive feature monitoring for season batches. No web dependencies."""
from bisect import bisect_right
import json
import math
from statistics import mean
from .cricket import build, games, NAMES
from .dataset import ROOT


def clean(rows):
    valid = []
    rejected = 0
    for row in rows:
        if (not isinstance(row, (tuple, list)) or len(row) != len(NAMES)
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in row)
                or row[3] not in (-1, 0, 1)):
            rejected += 1
        else:
            valid.append(row)
    return valid, rejected


def distance(a, b):
    a, b = sorted(a), sorted(b)
    return max(abs(bisect_right(a,v)/len(a) - bisect_right(b,v)/len(b))
               for v in set(a+b))


def compare(reference, current, year, missing_cards=0):
    a, bad_a = clean(reference)
    b, bad_b = clean(current)
    flags = 0
    features = []
    enough = min(len(a), len(b)) >= 30
    if a and b:
        for name, left, right in zip(NAMES, zip(*a), zip(*b)):
            gap = distance(left, right)
            flag = enough and gap >= .20
            flags += int(flag)
            features.append(dict(name=name, reference=mean(left), current=mean(right),
                                 gap=gap, flag=flag))
    status = ("Check data quality" if bad_a or bad_b or missing_cards else
              "Collect more matches" if not enough else
              "Review retraining" if flags >= 3 else
              "Inspect flagged features" if flags else "No drift flags")
    return dict(year=year, reference=len(a), current=len(b), rejected=bad_a+bad_b,
                missing=missing_cards, flags=flags, total=len(NAMES), enough=enough,
                status=status, features=sorted(features,key=lambda f:-f["gap"]))


def historical(rows):
    return {str(year): compare([x for y,x,_ in rows if year-3<=y<year],
                               [x for y,x,_ in rows if y==year],year)
            for year in range(2019,2027)}


if __name__ == "__main__":
    rows, _ = build(list(games()))
    target = ROOT/"static/monitoring.json"
    target.write_text(json.dumps(historical(rows), indent=2, allow_nan=False),encoding="utf8")
