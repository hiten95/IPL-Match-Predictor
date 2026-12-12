"""Track the saved benchmark or rerun evaluation and register fitted estimators."""
import argparse
import hashlib
import json
from pathlib import Path

import mlflow
import mlflow.sklearn
import mlflow.xgboost
from mlflow.models import infer_signature
import numpy as np

from src.ipl_predictor.compare import ROOT, NAMES, SETS, predict


def setup(directory, experiment):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    uri = "sqlite:///" + (directory / "mlflow.db").as_posix()
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    if not mlflow.get_experiment_by_name(experiment):
        mlflow.create_experiment(experiment, artifact_location=(directory / "artifacts").as_uri())
    mlflow.set_experiment(experiment)


def record(cfg, result, fitted=None, prefix="IPL"):
    family, setting, group = cfg
    features = [NAMES[i] for i in SETS[group]]
    with mlflow.start_run(run_name=family) as run:
        mlflow.set_tags({"source_kind": "refit" if fitted else "saved_report",
                         "test_year": "2026", "training_cutoff": "2025",
                         "report_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()})
        mlflow.log_params(dict(family=family, setting=setting, feature_set=group,
                               features=",".join(features)))
        values = {f"{split}_{k}": v for split in ("train", "test") for k,v in result[split].items()}
        values.update({k: result[k] for k in ("precision","recall","auc")})
        values["accuracy_gap"] = values["train_accuracy"] - values["test_accuracy"]
        mlflow.log_metrics(values)
        for year, scores in result["seasons"].items():
            mlflow.log_metric("validation_accuracy", scores["accuracy"], step=int(year))
        mlflow.log_dict(result, "diagnostics.json")
        if fitted:
            register(cfg, fitted, prefix)
        print(f"{family}: {run.info.run_id}")
        return run.info.run_id


def register(cfg, fitted, prefix):
    family, _, group = cfg
    model, sample = fitted
    params = {k:v for k,v in model.get_params().items() if isinstance(v,(str,int,float,bool))}
    mlflow.log_dict({k:str(v) for k,v in params.items()}, "estimator.json")
    example = sample[:, SETS[group]]
    options = dict(name="estimator", registered_model_name=f"{prefix}-{family}",
                   pip_requirements=(ROOT/"requirements-ml.txt").read_text().splitlines()[1:])
    if family == "XGBoost":
        info = mlflow.xgboost.log_model(model, model_format="ubj",
            signature=infer_signature(example, model.predict(example)), **options)
        loaded = mlflow.xgboost.load_model(info.model_uri)
    else:
        if family == "Forest":
            options["skops_trusted_types"] = ["sklearn.tree._tree.Tree"]
        info = mlflow.sklearn.log_model(model, pyfunc_predict_fn="predict_proba",
            signature=infer_signature(example, model.predict_proba(example)), **options)
        loaded = mlflow.sklearn.load_model(info.model_uri)
    np.testing.assert_allclose(predict(loaded,cfg,sample), predict(model,cfg,sample))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refit", action="store_true", help="Requires raw match files")
    parser.add_argument("--store", type=Path, default=ROOT/".tracking")
    args = parser.parse_args()
    setup(args.store, "IPL historical evaluation")
    saved = json.loads((ROOT/"model_results.json").read_text())
    fits = {}
    if args.refit:
        from evaluate_dashboard import report
        results = report(fits)
    else:
        results = json.loads((ROOT/"static/evaluation.json").read_text())
    for family, result in results.items():
        ref = saved["test"][family]
        for key, value in result["test"].items():
            if not np.isclose(value, ref[key]):
                raise ValueError(f"Stale test metric: {family}/{key}")
        record(ref["config"], result, fits.get(family))


if __name__ == "__main__":
    main()
