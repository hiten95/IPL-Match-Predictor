"""Compare the same six forecasts with equal and age-based training weights."""
from contextlib import closing
import json
import sqlite3
import numpy as np

from . import compare, toss
from .cricket import build, games
from .dataset import ROOT, DATABASE
from .form import probability


def weights(years, target):
    age = target - np.asarray(years)
    if np.any(age <= 0):
        raise ValueError("Only past seasons may be weighted")
    w = np.select([age == 1, age <= 3, age <= 6, age <= 11],
                  [1., .9, .7, .4], default=.2)
    return w / w.mean()


def configs(report):
    selected = {f: report["test"][f]["config"] for f in compare.FAMILIES}
    selected["All features"] = next(r["config"] for r in report["grid"] if r["config"][2]=="all")
    return selected


def main():
    report = json.loads((ROOT/"model_results.json").read_text())
    matches = list(games())
    rows, history = build(matches)
    years,x,y = map(np.asarray,zip(*rows))
    with closing(sqlite3.connect(DATABASE.as_uri()+"?mode=ro",uri=True)) as db:
        raw = db.execute("""SELECT match_date,team_a,team_b,Winner,toss_winner,toss_decision
                            FROM season_split ORDER BY match_date,match_id""").fetchall()
    ts = list(toss.samples(raw))
    assert np.allclose(x[:,0],[r[1] for r in ts])
    assert np.array_equal(y,[r[2] for r in ts])
    out = dict(training_matches=len(rows),through=max(g.end for g in matches),comparison={})
    for mode in ("equal","recent"):
        predictions = {name:[] for name in ["Form","Toss",*configs(report)]}
        targets = []
        for year in range(2019,2027):
            past,current = years < year, years == year
            w = weights(years[past],year) if mode=="recent" else None
            t = toss.train([r for r in ts if r[0]<year],w)
            for season,diff,_,sign,choice in ts:
                if season == year:
                    predictions["Form"].append(probability(t.weight,diff))
                    predictions["Toss"].append(t.predict(diff,sign,choice))
            for name,c in configs(report).items():
                model = compare.train(c,x[past],y[past],w)
                predictions[name].extend(compare.predict(model,c,x[current]))
            targets.extend(y[current])
        out["comparison"][mode] = {name:compare.metrics(np.asarray(targets),p)
                                   for name,p in predictions.items()}
    final = toss.train(ts)
    out["serving"] = dict(weighting="equal",form=final.weight,toss=final.offsets,
                          models=configs(report))
    snapshot = compare.export(history,rows,report,out["through"])
    for name,data in [("model_snapshot",snapshot),("recency_results",out)]:
        (ROOT/(name+".json")).write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(out,indent=2))


if __name__ == "__main__":
    main()
