"""Expanding-season model comparison and optional Flask forecast export."""
import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from .cricket import NAMES, build, games
from .dataset import ROOT
from .form import fit, probability

GROUPS = dict(form=(0,1), h2h=(2,), home=(3,), team=(4,5,6,7), players=(8,9), elo=(10,))
SETS = {"all": tuple(range(len(NAMES))), "last10": (1,), "context": (0,1,2,3),
        "strength": (4,5,6,7,8,9,10)}
for key, cols in GROUPS.items():
    SETS[key] = cols
    SETS["without_"+key] = tuple(i for i in SETS["all"] if i not in cols)

FAMILIES = ("Logistic", "Forest", "XGBoost")
YEARS = tuple(range(2019,2026))


def estimator(family, setting):
    if family == "Logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(
            C=(.001,.1)[setting], fit_intercept=False, max_iter=500))
    if family == "Forest":
        return RandomForestClassifier(n_estimators=100, max_depth=(2,5)[setting],
                                      min_samples_leaf=20, random_state=42, n_jobs=1)
    if family == "XGBoost":
        return XGBClassifier(n_estimators=60, max_depth=(1,3)[setting], learning_rate=.04,
                             min_child_weight=10, reg_lambda=10, tree_method="hist",
                             random_state=42, n_jobs=1)
    raise ValueError(family)


def train(config, x, y, weights=None):
    family, setting, features = config
    values = x[:,SETS[features]]
    kwargs = {}
    if weights is not None:
        repeated = np.tile(weights,2)
        if family == "Logistic":
            kwargs = dict(standardscaler__sample_weight=repeated,
                          logisticregression__sample_weight=repeated)
        else:
            kwargs = dict(sample_weight=repeated)
    return estimator(family,setting).fit(np.vstack([values,-values]), np.r_[y,1-y], **kwargs)


def predict(model, config, x):
    values = x[:,SETS[config[2]]]
    # Average both orientations so swapping teams reverses the forecast.
    p = model.predict_proba(values)[:,1].astype(float)
    q = model.predict_proba(-values)[:,1].astype(float)
    return .5 + .5*(p-q)


def credit(y,p):
    return np.where(p == .5,.5,((p>.5)==y).astype(float))


def metrics(y,p):
    p = np.asarray(p)
    safe = np.clip(p,1e-12,1-1e-12)
    return dict(accuracy=float(credit(y,p).mean()), brier=float(np.mean((p-y)**2)),
                log_loss=float(-np.mean(y*np.log(safe)+(1-y)*np.log1p(-safe))),
                ties=int(np.sum(p==.5)), matches=len(y))


def rank(scores):
    return (-scores["accuracy"],scores["brier"],scores["log_loss"])


def folds(years, targets):
    for year in targets:
        before, current = years < year, years == year
        if not before.any() or not current.any():
            raise ValueError(f"Missing training or evaluation data for {year}")
        yield before,current


def baseline(x,y,years,targets,frozen=False):
    result = []
    for earlier,current in folds(years,targets):
        mask = years < 2025 if frozen else earlier
        weight = fit(list(zip(x[mask,0],y[mask])))
        result.extend(probability(weight,d) for d in x[current,0])
    return np.array(result)


def select(x,y,years):
    valid = np.isin(years,YEARS)
    leaderboard, outputs = {}, {}
    for family in FAMILIES:
        for setting in range(2):
            for features in SETS:
                config = (family,setting,features)
                parts = []
                for earlier,current in folds(years,YEARS):
                    model = train(config,x[earlier],y[earlier])
                    parts.append(predict(model,config,x[current]))
                outputs[config] = np.concatenate(parts)
                leaderboard[config] = metrics(y[valid],outputs[config])
        print(f"Completed {family}",flush=True)
    winners = [min((c for c in leaderboard if c[0]==family),
                   key=lambda c:rank(leaderboard[c])) for family in FAMILIES]
    winners.sort(key=lambda c:rank(leaderboard[c]))
    return winners,leaderboard,outputs


def interval(y,p,reference):
    # Paired match bootstrap. Descriptive only, since teams recur.
    diff = credit(y,p)-credit(y,reference)
    draws = np.random.default_rng(42).choice(diff,(10000,len(diff))).mean(axis=1)
    return np.quantile(draws,[.025,.975]).tolist()


def evaluate(rows):
    years,x,y = (np.asarray(v) for v in zip(*rows))
    dev,test = next(folds(years,[2026]))
    winners,board,outputs = select(x[dev],y[dev],years[dev])
    valid = np.isin(years,YEARS)
    by_year = years[valid]
    base = baseline(x,y,years,YEARS)
    frozen = baseline(x,y,years,[2026],frozen=True)
    report = dict(selected=winners[0],validation={},test={},seasons={},grid=[])
    for c in sorted(board,key=lambda c:rank(board[c])):
        report["grid"].append(dict(config=c,**board[c]))
    for name,p in [("Even",np.full(valid.sum(),.5)),("Form",base)] + [
            (c[0],outputs[c]) for c in winners]:
        report["validation"][name] = metrics(y[valid],p)
        report["seasons"][name] = {str(year):metrics(y[valid][by_year==year],p[by_year==year])
                                   for year in YEARS}
    report["test"]["Even"] = metrics(y[test],np.full(test.sum(),.5))
    report["test"]["Form"] = metrics(y[test],frozen)
    for c in winners:
        model = train(c,x[dev],y[dev])
        p = predict(model,c,x[test])
        report["test"][c[0]] = dict(config=c,**metrics(y[test],p),
                                   accuracy_gap_vs_form_95=interval(y[test],p,frozen))
    return report


def export(history, rows, report, cutoff):
    config = report["selected"]
    _,x,y = (np.asarray(v) for v in zip(*rows))
    configs = {f:report["test"][f]["config"] for f in FAMILIES}
    configs["All features"] = next(r["config"] for r in report["grid"] if r["config"][2]=="all")
    models = {name:train(c,x,y) for name,c in configs.items()}
    teams = sorted(history.squad)
    pairs = {}
    for a,b in combinations(teams,2):
        neutral = history.vector(a,b,"")
        cases = np.array([neutral]*3)
        cases[:,NAMES.index("home")] = [-1,0,1]
        forecasts = {name:predict(models[name],c,cases).tolist() for name,c in configs.items()}
        pairs[a+"|"+b] = dict(wins=[history.pairs[a,b],history.pairs[b,a]],
                              probabilities=forecasts[config[0]], forecasts=forecasts)
    return dict(cutoff=cutoff,config=config,features=[NAMES[i] for i in SETS[config[2]]],
                test=report["test"][config[0]],teams={t:history.summary(t) for t in teams},
                configs=configs,pairs=pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,default=ROOT/"model_results.json")
    parser.add_argument("--snapshot",type=Path,default=ROOT/"model_snapshot.json")
    args = parser.parse_args()
    matches = list(games())
    rows,history = build(matches)
    report = evaluate(rows)
    snapshot = export(history,rows,report,max(g.end for g in matches))
    for path,obj in [(args.report,report),(args.snapshot,snapshot)]:
        path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps({k:report[k] for k in ("selected","validation","test")},indent=2))


if __name__ == "__main__":
    main()
