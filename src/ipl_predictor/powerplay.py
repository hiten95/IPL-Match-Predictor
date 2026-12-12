"""Season-by-season forecasts using previous six-over scoring margins."""
import json
import sqlite3
from collections import defaultdict, deque
from contextlib import closing
from itertools import groupby

from .dataset import ALIASES, DATABASE, ROOT
from .form import fit, probability


def opening_scores(match):
    scores = {}
    for innings in match["innings"]:
        if innings.get("super_over"):
            continue
        balls = [d for over in innings["overs"] if over["over"] < 6
                 for d in over["deliveries"]]
        legal = sum(not ({"wides", "noballs"} & d.get("extras", {}).keys()) for d in balls)
        if legal != 36:
            return {}
        team = innings["team"]
        scores[ALIASES.get(team, team)] = sum(d["runs"]["total"] for d in balls)
    return scores


def main():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT match_date, match_id, team_a, team_b, Winner "
                          "FROM season_split ORDER BY match_date, match_id").fetchall()
    files = {p.stem: p for p in (ROOT / "data/raw/ipl_json").rglob("*.json")}
    history = defaultdict(lambda: deque(maxlen=5))
    prior, all_errors = [], []
    for year, season in groupby(rows, key=lambda row: int(row[0][:4])):
        weight = fit(prior) if year >= 2021 else None
        errors = []
        for _, day in groupby(season, key=lambda row: row[0]):
            games = list(day)
            for _, _, a, b, winner in games:
                # Missing history slots have a neutral margin of zero runs.
                gap = (sum(history[a]) - sum(history[b])) / 5
                outcome = int(a == winner)
                if weight is not None:
                    errors.append((probability(weight, gap) - outcome)**2)
                prior.append((gap, outcome))
            for _, match_id, a, b, _ in games:
                scores = opening_scores(json.loads(files[match_id].read_bytes()))
                if a in scores and b in scores:
                    margin = scores[a] - scores[b]
                    history[a].append(margin)
                    history[b].append(-margin)
        if errors:
            print(f"{year}: {len(errors)} matches, Brier {sum(errors)/len(errors):.5f}")
            all_errors.extend(errors)
    print(f"Overall: {len(all_errors)} matches, Brier {sum(all_errors)/len(all_errors):.5f}")


if __name__ == "__main__":
    main()
