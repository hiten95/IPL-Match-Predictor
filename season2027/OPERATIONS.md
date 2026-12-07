# IPL 2027 match updates

Work in the existing IPL predictor project. Use official IPL or BCCI announcements, franchise releases and match scorecards. Preserve source links and the original team order. Do not invent dates, results or lineups. Keep the user's five, five and ten point rule unchanged. Use the real system clock for every live run.

## Inputs

- Update season2027/squads.json after the auction, replacements or trades. Keep all ten canonical team names. Record the publication date, status and official HTTPS source. Preserve exact player spellings or update corresponding IDs. The initial roster comes from the [IPL retention announcement](https://www.iplt20.com/news/article/tata-ipl-2027-player-retentions-announced).
- Map a verified player to their Cricsheet registry ID in season2027/player_ids.json. Leave uncertain players unmapped. Never match on surname alone.
- Add official fixtures to season2027/fixtures.json as an array of objects. Each needs a stable string id, canonical team names a and b, start in ISO 8601 including +05:30 or another offset, and an HTTPS source. Set home to a, b or neutral. Only enter a fixture once both teams and the start are known. Preserve the ID and order when it moves. Mark suspended fixtures with suspended set to true until a new start is verified.
- Before every lock, check that play has not started. If already underway, set actual_start to the verified first-ball timestamp, or suspend recording while checking. Never move the start forward to obtain a late forecast.
- At the toss, add toss as a_bat, a_field, b_bat or b_field, and announcement as the official source URL. Once both starting XIs are verified, add xi as an object keyed by the two full team names. Each value is an array of exactly 11 distinct roster names. Exclude unused substitutes and later impact replacements. Never infer pre-match XIs from participation records. Seek new official announcements ahead of each fixture.
- After a match add result as the winning team or no_result, and result_source as the official URL. Capture actual_start when available, especially if play began early. Verify and publish the result even if ball data is delayed.
- When available, put the matching [Cricsheet IPL JSON](https://cricsheet.org/downloads/) file in data/raw/ipl_json using its numeric match ID as the filename. Set cricsheet_id on that fixture. Verify date, teams, winner and identity links. Do not overwrite earlier source files. Re-run sync. Pending matches update form, head-to-head and Elo immediately on publication. Their missing deliveries do not contribute to team rates or player histories until the detailed file arrives.

## Publish and check

Run from the project root after updating inputs and whenever a fixture is approaching. Use the Python environment with requirements-ml.txt installed. The existing Windows installation that ran the training is available with this command.

```powershell
$env:OMP_NUM_THREADS = '1'
& 'D:\VS CODE\mlproject_kr\venv\python.exe' -B -m src.ipl_predictor.sync2027
```

A portable alternative is to install requirements-ml.txt into the project environment and run python -m src.ipl_predictor.sync2027. Check the command's exit status and summary. The Flask app reads published updates at each request. Inspect /season/2027 and /api/season/2027 or call season.published() locally. Verify a new eligible record was actually saved. Report missing access, unavailable sources, late checks and missed fixtures honestly.

The live database is data/processed/season2027.sqlite. Each successful changed publication also writes data/backups/season2027-latest.sqlite using SQLite's backup API. Both files are excluded from Git. Do not reset the ledger, edit locked forecasts or use simulated times against it. If a published result needs correction, preserve the ledger and flag the discrepancy for review.

## Evaluation

The first eligible sync within 24 hours of scheduled start saves the current forecast. A toss or confirmed XI creates a separate phase. Only the first forecast per phase counts. The clock is checked again after inference. Results and actual starts can disqualify a late forecast. No-result fixtures never contribute to accuracy. The dashboard reports coverage, missed fixtures, tie counts, accuracy and Brier by phase and model. No historical replay or interactive scenario counts as a real 2027 forecast.

The fitted models use equal weights through 2026. Team history advances with verified 2027 results. The all-features model uses the registered squad as a proxy, then separately recomputes player features for a confirmed XI. This changes the player pool compared with historical training and needs prospective evaluation. Players without linked history contribute no performance observations.

Scheduled checks require an available computer, working project access and timely sources. When the schedule is released, compare fixture dates and times with the automated windows. Flag gaps, including late changes and matches beyond June. A missed forecast must remain missed.
