"""Run offline after regenerating model_results.json with compare."""
import json
import numpy as np
from scipy.stats import binomtest
from sklearn.metrics import confusion_matrix, roc_auc_score, roc_curve, precision_score, recall_score
from src.ipl_predictor.compare import ROOT, SETS, NAMES, FAMILIES, train, predict, metrics, build, games


def calibration(actual, probabilities):
    bands = []
    # Put forecasts on a boundary in the higher band, including 100% in the last.
    groups = np.digitize(probabilities, [0.4, 0.5, 0.6])
    for index, label in enumerate(("Below 40%", "40 to <50%", "50 to <60%", "60% or more")):
        mask = groups == index
        if mask.any():
            wins = int(actual[mask].sum())
            matches = int(mask.sum())
            interval = binomtest(wins, matches).proportion_ci(method="wilson")
            bands.append(dict(band=label, matches=matches, wins=wins,
                              lower=float(interval.low), upper=float(interval.high),
                              predicted=float(probabilities[mask].mean()),
                              observed=float(actual[mask].mean())))
    return bands


def report(fits=None):
    saved = json.loads((ROOT / "model_results.json").read_text())
    years, x, y = map(np.asarray, zip(*build(list(games()))[0]))
    a, b = years < 2026, years == 2026
    out = {}
    for name in FAMILIES:
        ref = saved["test"][name]
        cfg = ref["config"]
        model = train(cfg, x[a], y[a])
        if fits is not None:
            fits[name] = (model, x[b])
        p = predict(model, cfg, x[b])
        test = metrics(y[b], p)
        print(name, test, flush=True)
        for key in test:
            if not np.isclose(test[key], ref[key], atol=1e-6):
                raise ValueError((name,key,ref[key],test[key]))
        fit = metrics(y[a], predict(model, cfg, x[a]))
        fpr, tpr, _ = roc_curve(y[b], p)
        # Change in Brier score when one feature is shuffled across test rows.
        rng = np.random.default_rng(42)
        effects = {}
        for j in SETS[cfg[2]]:
            samples = np.tile(x[b], (40,1,1))
            for sample in samples:
                rng.shuffle(sample[:, j])
            scores = predict(model,cfg,samples.reshape(-1,x.shape[1])).reshape(40,-1)
            effects[NAMES[j]] = float(np.mean((scores-y[b])**2)-test["brier"])
        out[name] = dict(train=fit, test=test, seasons=saved["seasons"][name],
            matrix=confusion_matrix(y[b],p>.5,labels=[1,0]).tolist(),
            precision=float(precision_score(y[b],p>.5)),recall=float(recall_score(y[b],p>.5)),
            auc=float(roc_auc_score(y[b],p)),roc=list(zip(fpr.tolist(),tpr.tolist())),
            effects=effects, calibration=calibration(y[b], p))
    return out


if __name__ == "__main__":
    (ROOT/"static/evaluation.json").write_text(json.dumps(report(),indent=2,allow_nan=False),encoding="utf8")
