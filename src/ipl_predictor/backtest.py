"""Expanding-window evaluation. Input rows must be in date and match-ID order."""
from contextlib import closing
from itertools import groupby
import sqlite3

from .dataset import DATABASE
from .form import features, fit, probability


def forecasts(rows, first_season=2021):
    prior = []
    for year, season in groupby(features(rows), key=lambda sample: sample[0]):
        samples = [(x, y) for _, x, y in season]
        if year >= first_season and prior:
            weight = fit(prior)
            for x, y in samples:
                yield year, probability(weight, x), y
        prior.extend(samples)


def main():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""SELECT match_date, team_a, team_b, Winner,
            CAST(substr(match_date,1,4) AS INTEGER) FROM season_split
            ORDER BY match_date, match_id""")
        total = count = wins = seasons = 0
        for year, group in groupby(forecasts(rows), key=lambda r: r[0]):
            errors = [(p-y)**2 for _,p,y in group]
            score = sum(errors)/len(errors)
            wins += score < .25
            seasons += 1
            total += sum(errors)
            count += len(errors)
            print(f"{year}: {len(errors)} matches, Brier {score:.5f}")
        print(f"Overall: {count} matches, Brier {total/count:.5f}; below 0.25 in {wins}/{seasons} seasons.")


if __name__ == "__main__":
    main()
