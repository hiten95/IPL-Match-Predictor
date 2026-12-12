# IPL Match Predictor engineering guide

[Return to the project overview](README.md) · [Run the demo](README.md#run-locally)

## Host on AWS EC2

The [CloudFormation template](deploy/ec2.json) creates a dedicated Ubuntu 24.04
`t3.micro` with a 12 GiB encrypted root disk and a public IPv4 address. This can
incur charges. Have the AWS account owner review regional pricing, credits and
the stack before creation. The default deployment is private over SSH.

1. In the Mumbai region, create or select an EC2 key pair. Keep the private key
   on your computer. Choose a VPC and a public subnet in that VPC.
2. In CloudFormation, create a stack named `ipl-predictor` by uploading
   `deploy/ec2.json`. Enter the key pair, VPC, subnet and your public IPv4
   address followed by `/32`. Review costs before submitting.
3. After creation, copy PublicIP from Outputs. Verify the initial SSH host key
   against the instance system log. From the project folder run the following,
   substituting the actual address and local key filename.

```powershell
.\.venv\Scripts\python deploy/ec2.py PUBLIC_IP "$HOME\Downloads\ipl.pem"
```

The script uploads the app and consistent database copies, starts Docker Compose,
checks the API and opens an SSH tunnel. Visit <http://127.0.0.1:5055/> while it
runs. Closing the tunnel leaves the server running. Reconnect without redeploying
with `ssh -i PATH_TO_KEY -N -L 127.0.0.1:5055:127.0.0.1:5050 ubuntu@PUBLIC_IP`.
Keep port 5050 closed to the internet. Public browser access requires a separate
HTTPS endpoint and a decision about who should have access.

Keep the local databases authoritative. Re-run the script after syncing results.
Each deployment creates a new snapshot under `~/ipl/releases` on EC2. Monitor disk
usage and retain backups off-instance. Stopping can change the public IP and
storage can still incur charges. Deleting the stack terminates the instance and
deletes its root disk, including the remote copies.

## Run with Docker

Start Docker Desktop in Linux container mode, or use Docker Engine with Compose.
Run the commands below from the project folder.

If you already have `data/processed/ipl_matches.sqlite`, start the website directly.

```sh
docker compose up --build --wait
```

Open [Match predictor](http://127.0.0.1:5050/) or [Season tracker](http://127.0.0.1:5050/season/2027).
The server listens locally. If port 5050 is busy, set `$env:IPL_PORT = "5053"` in
PowerShell before starting and open port 5053 instead.

```sh
docker compose ps
docker compose logs web
docker compose down
```

### First run from a fresh checkout

For a quick demo, copy the bundled snapshot as described in the README. To rebuild from source, use the following steps. Extract the [Cricsheet IPL JSON](https://cricsheet.org/downloads/)
for 2008–2026 into `data/raw/ipl_json/`. Keep 2027 updates in the season ledger.
Build the historical database once with the following commands. Running the dataset
command again replaces the historical match rows.

```sh
docker compose build web
docker compose run --rm dataset
docker compose up --wait
```

On Linux, first run `mkdir -p data/processed` and
`export IPL_UID=$(id -u) IPL_GID=$(id -g)` so the dataset job can write as your user.
Ensure the web container (UID 10001) can read the resulting database.

The web image runs Waitress as a non-root user. It mounts `data/processed/`
read-only, so both SQLite files survive container removal. The optional
`season2027.sqlite` supplies published updates. Without it the tracker shows
the bundled squads and an empty record. Continue running [season sync](season2027/OPERATIONS.md)
and training on the host. Rebuild after changing code, bundled JSON or templates.
Restart with `docker compose restart web` after replacing the historical database.
The health check requests `/metrics` to verify that the application can read its data.

## 2027 season tracker

Open `/season/2027` for squads, confirmed XIs, timestamped predictions and prospective results. See [season operations](season2027/OPERATIONS.md) for inputs, deadlines and backups. The public JSON view is `/api/season/2027`.

The six fitted forecasts now use all 1,050 decided matches in the current-franchise dataset from 2008 through 2026. Team histories update separately during 2027. Reproduce the weighting comparison with `python -m src.ipl_predictor.recency`, then run `python -m src.ipl_predictor.sync2027` to publish the current roster and fixture state. Both commands need requirements-ml.txt and the original data.

[Recency results](recency_results.json) compare equal weights against relative age weights of 1.0, 0.9, 0.7, 0.4 and 0.2 for the preceding 1, 2–3, 4–6, 7–11 and 12+ seasons, normalized to mean one. Equal weights won five of six Brier comparisons across 541 matches. The configurations were selected using historical results, so this is exploratory. The 2027 ledger provides a separate forward evaluation.

## Five-match rule with Elo

The first estimate on the page starts at 50% per team. Compare each team's wins in its five most recent decided matches, then compare wins in the five most recent meetings between those teams. Each comparison transfers five percentage points to its leader. Ties transfer nothing. If fewer than five results exist, the rule uses the available results and shows the counts. A meeting can count in both comparisons.

The higher Elo rating transfers another ten percentage points, regardless of the rating gap. Equal ratings transfer nothing. Elo starts at 1500, uses K = 20, updates after each match day and carries across seasons. When all three comparisons favor one team, the estimate reaches 70% versus 30%.

These weights are assumptions. In `POST /predict`, read `five_match_rule.probabilities` for this estimate and `form`, `head_to_head` and `elo` inside that object for the breakdown. The original fitted forecast and toss model remain separate.

On 73 historical matches in 2026, the combined rule picked 35 winners, missed 28 and gave 10 even splits. Counting even splits as half correct, accuracy stayed at 54.79% after adding Elo. The Brier score worsened from 0.24836 to 0.25589. Lower is better. The replay uses only earlier match days. See `GET /metrics` for each season.

## Optional post-toss forecast

Choose the toss winner and decision to compare the five-match forecast before and after the toss. Leave the selector on “Before the toss” when the result is unknown. The other models remain pre-toss.

| Period | Matches | Before accuracy | After accuracy | Before Brier | After Brier |
|---|---:|---:|---:|---:|---:|
| 2019–2025 | 468 | 51.28% | 51.92% | 0.25046 | 0.25061 |
| 2026 | 73 | 52.05% | 61.64% | 0.25002 | 0.24173 |

The post-toss model picked 45 winners in 2026. Its earlier probability scores were slightly worse overall. The 2026 season has already been examined in this project, so the gain needs confirmation on future fixtures. A tied forecast receives half credit.

Each decision has a separate fitted adjustment to the toss winner's log odds. This measures an association and cannot establish that choosing to bat or field causes a win. For 2019–2025, both forecasts fit on earlier seasons. The historical 2026 comparison freezes coefficients through 2024. The current app refits through 2026. Form updates only after each match day.

Run `python -m src.ipl_predictor.toss` for season scores. The optional `toss` field on `POST /predict` accepts `unknown`, `a_bat`, `a_field`, `b_bat` or `b_field`. The letter identifies the toss winner. Read the new forecast from `post_toss.probabilities`. With no toss result, `post_toss` is null. The original `probabilities` field stays unchanged.

## Model comparison

The API returns five-match form under probabilities. The homepage leads with the fixed rule. The app also shows three experimental models, a forecast with every feature, and team statistics. Choose the ground to see how the full model responds. Training ends on 31 May 2026. The season tracker can incorporate later verified results and lineups.

| Model | 2019–25 accuracy | 2026 accuracy | 2026 Brier score |
|---|---:|---:|---:|
| Even split | 50.00% | 50.00% | 0.25000 |
| Five-match form | 51.28% | 52.05% | 0.25002 |
| Logistic regression | 53.10% | 53.42% | 0.25321 |
| Random forest | 54.59% | 47.95% | 0.25621 |
| XGBoost | 53.74% | 46.58% | 0.25148 |

An exact 50/50 forecast earns half credit for accuracy. The form baseline tied on 20 of 73 matches in 2026. Lower Brier scores indicate better probability estimates. None of the three challengers beat the form baseline on that measure. Logistic regression picked 39 winners, just one more than the form baseline's 38 points with tie credit. The paired bootstrap intervals for all accuracy differences include zero. They are approximate because matches share teams.

### How the comparison works

The search tested 16 feature sets and two settings for each of three algorithms. Each season from 2019 through 2025 used training matches from earlier seasons only. We selected by pooled accuracy across 468 matches, breaking ties with Brier score and then log loss. These selection scores can be optimistic. The three family winners all used only team batting and bowling rates. The strongest full-feature configuration reached 52.24% during selection.

The 2026 comparison uses each selected configuration fitted through 2025. The historical baseline retains its original coefficient fitted through 2024. Earlier project work already examined 2026, so future matches are needed for independent confirmation. The app's experimental forecasts refit through 2026 after evaluation. Keep these settings fixed when collecting new results.

### What the features measure

- Five- and ten-match win rates use half credit for missing early history. Head-to-head compares historical wins with four neutral games of smoothing.
- Home advantage flags a primary ground by stadium name. Relocations, shared grounds and special hosting arrangements can make this approximate. Unknown grounds are neutral.
- Ten-match batting and bowling strength use runs per over, wickets lost, bowling economy and wickets taken per 120 legal balls. Rates include a neutral prior of 120 balls.
- Player estimates use stable Cricsheet IDs and the previous recorded squad. They pool up to 20 recent appearances per player for strike rate and a bowling score that credits 15 runs per wicket and subtracts runs conceded, per ball. Transfers and lineup changes can make the proxy stale.
- Elo tracks opponent strength. The comparison excludes super overs from rate statistics and uses only decided games between franchises in the project's current-team cohort. That retrospective filter limits generalization.

Results enter history only after the final recorded match date. Both team orders are included in training and averaged at prediction time. The current match's lineup, toss, deliveries and outcome are unavailable to its feature calculation. The app reads a precomputed snapshot, so it needs no training libraries to serve forecasts.

### Reproduce the experiment

For a fresh checkout, extract the Cricsheet files as described below and run `python build_dataset.py` first. Then run these commands from the project root.

```powershell
.\.venv\Scripts\python -m pip install -r requirements-ml.txt
.\.venv\Scripts\python -m src.ipl_predictor.compare
.\.venv\Scripts\python -m unittest discover -s tests -v
node --test tests/fixture.test.cjs
.\.venv\Scripts\python app.py
```

[model_results.json](model_results.json) contains all 96 configurations, season scores, tie counts, log loss and paired accuracy intervals. [model_snapshot.json](model_snapshot.json) stores forecasts for every pairing and three ground choices. After changing training data or features, regenerate the models, run the season sync and restart Flask. A missing snapshot or mismatched cutoff disables experimental forecasts. The JSON prediction endpoint accepts optional `home` values `a`, `b` or `neutral` and returns comparisons under `experiment.forecasts`.

## Does recent form help?

Run `python -m src.ipl_predictor.backtest` to reproduce a six-season historical evaluation. Before each season from 2021 through 2026, fit the model using only earlier seasons. Update each team's last-five history after each match day. Over 422 matches the model scored 0.25038 on Brier score, beating a constant 0.25000 in two of six seasons. Recent form alone has not shown a reliable advantage in this dataset. This retrospective analysis uses a cohort selected for the 2027 project. The app now uses a separate fit through 2026.

The GitHub Actions workflow runs the data-independent model and selector tests on pushes and pull requests. For the complete integration suite, run the local tests below with the SQLite dataset available.

## Portfolio walkthrough

Start the app using the Windows commands below. If an older copy is running, stop it with Ctrl+C in its terminal and restart it. Open the home page and select Mumbai Indians and Chennai Super Kings. Explain that each team's previous five decided matches supply the model input. Then run these in a second PowerShell terminal to request the same forecast and inspect its held-out evaluation.

```powershell
$fixture = @{team_a='Mumbai Indians'; team_b='Chennai Super Kings'} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5050/predict -ContentType 'application/json' -Body $fixture | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:5050/metrics
```

The probabilities sum to one. Swap the team names to show that the forecast follows the team. Finish with the finding from 2026: recent form scored about the same as assigning each team a 50% chance, so this experiment has yet to demonstrate a predictive advantage.

Run `python -m src.ipl_predictor.elo` to evaluate opponent-adjusted team strength on 2025. Each team starts at 1500. The update factor is fixed at 20, with ratings carried across seasons and updated only after the day's predictions. Only decided matches in the current-team dataset contribute.

Open `IPL Predictor.code-workspace` in VS Code and select the project virtual environment. To launch the local Flask demo on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python app.py
```

Visit http://127.0.0.1:5050 and choose two teams. The app uses static form through the latest completed match in the database, with no live feed. The selected coefficient was fitted on 2008–2024 and kept fixed after 2025 validation. Run `python -m src.ipl_predictor.predict` for the 2026 walk-forward evaluation. It scored 0.25002 versus 0.25000 for even odds over 73 matches.

## Project layout

```text
data/raw/ipl_json/     Original Cricsheet match files
data/processed/       Working SQLite database
data/backups/         Original and pre-filter database snapshots
src/ipl_predictor/    Dataset pipeline and normalization rules
sql/                  Season split definition
tests/                Regression tests for the current snapshot
build_dataset.py      Pipeline entry point
```

Run `python -m src.ipl_predictor.baseline` from the root to compare the historical toss-winner win rate with a 50/50 prediction. Both are scored on 2025 matches using mean squared probability error (Brier score). The command opens the database read-only.

## Rebuild and verify

For a fresh checkout extract the [Cricsheet IPL JSON](https://cricsheet.org/downloads/) into `data/raw/ipl_json/`. No external Python packages are needed for this stage.

```powershell
python build_dataset.py
.\.venv\Scripts\python -m unittest discover -s tests -v
```

The rebuild replaces generated rows from the JSON input. It leaves backups and raw files untouched.

## Read the split

In `data/processed/ipl_matches.sqlite`, the `matches` table holds all 1,058 matches. The `season_split` SQL view labels the 1,050 matches with a recorded winner.

```sql
SELECT split, COUNT(*) FROM season_split GROUP BY split;
SELECT * FROM season_split WHERE split = 'train' ORDER BY match_date, match_id;
```

Train on 2008–2024, select the model using 2025 and reserve 2026 for final evaluation. Use `Winner` as the target and exclude it from inputs. The existing `venue_group` reflects all seasons for app display. During model evaluation learn venue categories from training data only.
## Recent form experiment

Run `python -m src.ipl_predictor.form`. Form is the win fraction over each team's five most recent decided matches in the current-team dataset. Missing history slots count as half a win. Results from the same day are withheld until all predictions for that date are made. A logistic regression learns one coefficient for the difference in form from training seasons. In validation the coefficient stays fixed while team histories update after each match day.


## MLflow tracking

Run from the repository root with Python 3.12 or 3.13 in a dedicated environment.
The Render service does not require MLflow.

```powershell
python -m venv .tracking/venv
.tracking/venv/Scripts/python -m pip install -r requirements-tracking.txt
.tracking/venv/Scripts/python track_models.py
.tracking/venv/Scripts/mlflow ui --backend-store-uri sqlite:///.tracking/mlflow.db --host 127.0.0.1 --port 5000
```

Open http://127.0.0.1:5000 and select **IPL historical evaluation**.
Each invocation creates three runs. Compare train and test accuracy, accuracy gap,
Brier score, log loss, precision, recall, AUC and yearly validation accuracy.
The diagnostics.json artifact contains the confusion matrix, ROC points and permutation scores.
The default command imports saved metrics only and requires no raw match files.

For actual model versions, prepare the raw Cricsheet files as described above
and run `.tracking/venv/Scripts/python track_models.py --refit`.
This fits through 2025 and checks the 2026 results against the saved benchmark.
Each successful refit adds a version under IPL-Logistic, IPL-Forest and IPL-XGBoost.
These are historical estimators, separate from the web app. Use the native sklearn or XGBoost
loader with the original configuration and compare.predict on full feature rows
to reproduce the two-orientation average. Raw predict_proba alone differs.
Keep .tracking in place because artifact URIs use absolute paths. Keep the UI local.
CI runs use disposable storage and synthetic models for registry tests.

### PostgreSQL compatibility checks

The hosted app still reads SQLite. GitHub Actions creates a temporary PostgreSQL 16
database named ipl_ci for each run. The postgres job uses synthetic fixtures to
exercise sync2027.sync and season.published with an explicit postgres_url.
It checks transaction rollback, duplicate prevention, immutable records and
reads after reconnecting. The database is discarded after the job. No Render
credentials, remote database or migration of live data are needed.

### Feature monitoring

Open /monitoring for seasonal data quality checks and feature drift. After rebuilding
the historical database with the raw match files present, run
`python -m src.ipl_predictor.monitoring` and commit static/monitoring.json.
The report uses three earlier seasons as a rolling reference. A KS distance of
0.20 triggers review once both samples have 30 rows. Three flags prompt a
retraining review. These descriptive rules do not trigger automatic training.

The season sync adds a 2027 comparison to new snapshots that have completed
results. Only a server reading that ledger sees those updates. The free Render
demo defaults to the checked-in reports. No visitor inputs are collected.

### Interactive API reference

Open /docs on the running Flask server. Expand an operation, choose **Try it out**,
then **Execute** to inspect the real response. The OpenAPI 3.0.3 document is at
/openapi.json. GET /metrics and GET /api/season/2027 read published data.
POST /predict accepts two different current team names and optional home and
toss fields. It does not write to the season ledger. Swagger UI assets are
served locally. Reinstall requirements.txt when upgrading an existing checkout.
