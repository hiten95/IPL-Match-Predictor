# IPL Match Predictor

## Does recent form help?

Run `python -m src.ipl_predictor.backtest` to reproduce a six-season historical evaluation. Before each season from 2021 through 2026, fit the model using only earlier seasons. Update each team's last-five history after each match day. Over 422 matches the model scored 0.25038 on Brier score, beating a constant 0.25000 in two of six seasons. Recent form alone has not shown a reliable advantage in this dataset. This retrospective analysis uses a cohort selected for the 2027 project. Its annually refitted models differ from the frozen coefficient used by the app.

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

The current workspace includes the input data. For a fresh checkout extract the [Cricsheet IPL JSON](https://cricsheet.org/downloads/) into `data/raw/ipl_json/`. No external Python packages are needed for this stage.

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

