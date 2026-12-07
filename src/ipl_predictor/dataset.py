"""Build IPL matches with historical venues and a separate venue group."""
import json
import sqlite3
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / "data/processed/ipl_matches.sqlite"
ALIASES = {
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
}
TEAMS_2027 = {
    "Chennai Super Kings", "Delhi Capitals", "Gujarat Titans",
    "Kolkata Knight Riders", "Lucknow Super Giants", "Mumbai Indians",
    "Punjab Kings", "Rajasthan Royals", "Royal Challengers Bengaluru",
    "Sunrisers Hyderabad",
}
VENUE_ALIASES = {
    "M Chinnaswamy Stadium, Bangalore": "M Chinnaswamy Stadium, Bengaluru",
    "Feroz Shah Kotla, Delhi": "Arun Jaitley Stadium",
    "Punjab Cricket Association Stadium, Mohali, Chandigarh":
        "Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh",
    "Subrata Roy Sahara Stadium, Pune": "Maharashtra Cricket Association Stadium, Pune",
    # Group both eras of the rebuilt Motera ground by site.
    "Sardar Patel Stadium, Motera, Ahmedabad": "Narendra Modi Stadium, Ahmedabad",
}


def main():
    rows = []
    for path in sorted((ROOT / "data/raw/ipl_json").rglob("*.json")):
        info = json.loads(path.read_text(encoding="utf-8"))["info"]
        a, b = info["teams"]
        toss, outcome = info["toss"], info["outcome"]
        winner = outcome.get("winner") or outcome.get("eliminator") or outcome.get("bowl_out")
        if toss["winner"] not in (a, b) or winner not in (None, a, b):
            raise ValueError(f"Unexpected team in {path.name}")
        a, b = ALIASES.get(a, a), ALIASES.get(b, b)
        if a not in TEAMS_2027 or b not in TEAMS_2027:
            continue
        venue = VENUE_ALIASES.get(info["venue"], info["venue"])
        rows.append((path.stem, info["dates"][0], a, b, venue,
                     ALIASES.get(toss["winner"], toss["winner"]), toss["decision"],
                     ALIASES.get(winner, winner)))
    if not rows:
        raise ValueError("No JSON files found under ipl_json")
    # Latest completed hosting season plus the ten busiest historical grounds.
    # Include ties at tenth place, and any 2027 venues in future source files.
    counts = Counter(row[4] for row in rows)
    cutoff = sorted(counts.values(), reverse=True)[min(10, len(counts)) - 1]
    keep = {v for v, n in counts.items() if n >= cutoff}
    keep.update(row[4] for row in rows if row[1][:4] in {"2026", "2027"})
    rows = [row + (row[4] if row[4] in keep else "Other venue",) for row in rows]
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE) as db:
        db.execute("BEGIN")
        db.execute("""CREATE TABLE IF NOT EXISTS matches (
            match_id TEXT PRIMARY KEY, match_date TEXT NOT NULL,
            team_a TEXT NOT NULL, team_b TEXT NOT NULL, venue TEXT NOT NULL,
            toss_winner TEXT NOT NULL, toss_decision TEXT NOT NULL
            CHECK(toss_decision IN ('bat','field')), Winner TEXT)""")
        db.execute("DELETE FROM matches")
        if "venue_group" not in {c[1] for c in db.execute("PRAGMA table_info(matches)")}:
            db.execute("ALTER TABLE matches ADD COLUMN venue_group TEXT NOT NULL DEFAULT 'Other venue'")
        db.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?,?)", rows)
        assert set(db.execute("SELECT * FROM matches")) == set(rows)
        db.execute((ROOT / "sql/season_split.sql").read_text(encoding="utf-8"))
    print(f"Verified {len(rows)} matches; {sum(r[7] is None for r in rows)} without a winner.")


if __name__ == "__main__":
    main()
