# IPL Match Predictor

[![Predictor checks](https://github.com/hiten95/IPL-Match-Predictor/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/hiten95/IPL-Match-Predictor/actions/workflows/checks.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-24243A?logo=flask)
![MLflow](https://img.shields.io/badge/MLflow-tracking-126AAF?logo=mlflow&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-1675C1?logo=docker&logoColor=white)

**Can recent cricket statistics improve on a constant 50% probability?** This project tests that question across IPL seasons, exposes the results through a Flask API and tracks changes in the data over time.

[Live app](https://ipl-match-predictor-hiten95.onrender.com/) · [Evaluation](https://ipl-match-predictor-hiten95.onrender.com/evaluation) · [Monitoring](https://ipl-match-predictor-hiten95.onrender.com/monitoring) · [Swagger UI](https://ipl-match-predictor-hiten95.onrender.com/docs) · [Engineering guide](ENGINEERING.md)

## What the experiment found

Logistic regression classified **39 of 73** matches correctly in 2026. All three trained models had higher probability error than a constant 50% estimate. The sample is small, and the paired accuracy intervals include zero. The historical results do not establish a reliable predictive advantage.

[![Evaluation dashboard showing training and test accuracy, ROC AUC, Brier score and log loss for three models](docs/evaluation.png)](https://ipl-match-predictor-hiten95.onrender.com/evaluation)

| Model | 2019–25 validation accuracy | 2026 accuracy | 2026 Brier score ↓ |
|---|---:|---:|---:|
| Constant 50% | 50.00% | 50.00% | 0.25000 |
| Logistic regression | 53.10% | 53.42% | 0.25321 |
| Random forest | 54.59% | 47.95% | 0.25621 |
| XGBoost | 53.74% | 46.58% | 0.25148 |

Brier score measures the mean squared error of the probabilities. Lower is better. An exact 50/50 prediction receives half credit for accuracy. The homepage also displays a separate hand-coded rule. Its weights are fixed assumptions.

## ML pipeline

```mermaid
flowchart TD
    A["Cricsheet match files"] --> B["Normalize teams and venues"]
    B --> C["Build 11 features from prior matches"]
    C --> D["Walk forward through 2019–2025"]
    D --> E["Select configurations on 468 matches"]
    E --> F["Fit through 2025 and evaluate 2026"]
    F --> G["Evaluation report"]
    F --> H["Optional MLflow runs"]
    E --> I["Refit through 2026 for the demo"]
    I --> J["Model snapshot"]
    C --> K["Seasonal drift report"]
```

The benchmark uses 977 earlier matches for training and 73 for testing. A match enters the feature history only after its final recorded date. The deployed comparison models use a subsequent refit on all 1,050 decided matches in the selected franchise cohort. Earlier analyses already examined 2026, so a new season is needed for independent confirmation.

[Selection code](src/ipl_predictor/compare.py) · [96 configurations](model_results.json) · [Reproduction steps](ENGINEERING.md#reproduce-the-experiment)

## System architecture

```mermaid
flowchart TD
    U["Browser or API client"] --> W["Waitress on Render"]
    W --> F["Flask application"]
    F --> S[("SQLite match history")]
    F --> J["Model snapshot and JSON reports"]
    F --> L["Optional season ledger"]
    F --> V["HTML dashboards and JSON API"]
    G["GitHub main"] --> R["Render build"]
    R --> W
    G --> T["GitHub Actions"]
    T --> P["Temporary PostgreSQL tests"]
    T --> M["MLflow registry checks"]
    T --> D["Docker and API tests"]
```

The web service reads precomputed experiments. Training and MLflow run separately. SQLite supplies the live demo. PostgreSQL runs in a disposable CI service for ledger compatibility tests.

## Monitoring

The 2026 report compares 73 matches with 215 from 2023–25. None of the 11 features crossed the 0.20 Kolmogorov–Smirnov distance threshold. This check measures changes in feature distributions. It cannot establish accuracy.

<details>
<summary>View the monitoring dashboard and review rules</summary>

![Monitoring dashboard with sample sizes, data quality counts and feature distances](docs/monitoring.png)

Both groups need at least 30 valid rows. Three flagged features prompt a manual retraining review. Missing scorecards and rejected rows take priority. These thresholds are project heuristics. [Monitoring code](src/ipl_predictor/monitoring.py)

</details>

## Run locally

Use Python 3.13 and PowerShell. The repository includes a historical SQLite snapshot for the demo. Raw scorecards are required only for rebuilding data and training.

```powershell
git clone https://github.com/hiten95/IPL-Match-Predictor.git
Set-Location IPL-Match-Predictor
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
New-Item -ItemType Directory -Force data/processed | Out-Null
if (-not (Test-Path data/processed/ipl_matches.sqlite)) {
    Copy-Item deploy/history.sqlite data/processed/ipl_matches.sqlite
}
.\.venv\Scripts\python app.py
```

Open [the local app](http://127.0.0.1:5050/) or [local API docs](http://127.0.0.1:5050/docs). For Docker, prepare the same SQLite file and run `docker compose up --build --wait` instead of starting Python.

## API reference

| Method | Route | Response |
|---|---|---|
| GET | [/metrics](https://ipl-match-predictor-hiten95.onrender.com/metrics) | Test scores and baseline metrics |
| GET | [/api/season/2027](https://ipl-match-predictor-hiten95.onrender.com/api/season/2027) | Published fixtures, records and squads |
| POST | `/predict` | A team comparison without writing a season record |

[OpenAPI specification](https://ipl-match-predictor-hiten95.onrender.com/openapi.json) · [Season publishing procedure](season2027/OPERATIONS.md)

## Deploy on Render

Use [render.yaml](render.yaml) as a Blueprint with a unique service name or configure a Python web service from the main branch. The demo uses Singapore and the free instance type.

| Setting | Value |
|---|---|
| Build | `pip install -r requirements.txt waitress==3.0.2 && mkdir -p data/processed && cp deploy/history.sqlite data/processed/ipl_matches.sqlite` |
| Start | `waitress-serve --listen=0.0.0.0:$PORT --call app:create_app` |
| Health check | `/metrics` |

After deployment, check the commit in Render and open `/metrics` and `/docs`. The packaged history survives redeploys because each build copies it from Git. Changes made only to the running instance can disappear. The hosted demo does not automatically ingest new scorecards or retain a writable season ledger.

[Docker](ENGINEERING.md#run-with-docker) · [MLflow](ENGINEERING.md#mlflow-tracking) · [PostgreSQL tests](ENGINEERING.md#postgresql-compatibility-checks) · [Optional EC2 setup](ENGINEERING.md#host-on-aws-ec2)

## Data attribution

Historical results and derived statistics use [Cricsheet IPL data](https://cricsheet.org/downloads/) under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/). The project normalizes franchise and venue names and filters matches to the current franchise cohort. This is an independent educational project.

