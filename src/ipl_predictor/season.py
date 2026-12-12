"""IPL 2027 fixture validation, immutable forecast storage and prospective scoring."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sqlite3
from urllib.parse import urlparse

from .dataset import ROOT, TEAMS_2027
from .toss import scores

BASE = ROOT / "season2027"
LEDGER = ROOT / "data/processed/season2027.sqlite"
IST = timezone(timedelta(hours=5, minutes=30))


def read(path):
    return Path(path).read_text(encoding="utf8")


def inputs():
    return tuple(json.loads(read(BASE / name)) for name in
                 ("squads.json", "fixtures.json", "player_ids.json"))


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Include the time zone in each timestamp")
    return dt.astimezone(timezone.utc)


def source(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("A dated public source URL is required")


def validate(squads, fixtures, ids, now):
    teams = squads["teams"]
    source(squads["source"])
    if set(teams) != TEAMS_2027:
        raise ValueError("Check the ten franchise names")
    names = [p for squad in teams.values() for p in squad]
    if len(set(names)) != len(names) or any(not p.strip() for p in names):
        raise ValueError("Duplicate or blank squad member")
    mapped = [ids[p] for p in names if p in ids]
    if len(mapped) != len(set(mapped)):
        raise ValueError("Duplicate player ID")
    seen = set()
    for f in fixtures:
        a,b = f["a"],f["b"]
        start = instant(f["start"])
        if not f["id"] or f["id"] in seen or start.astimezone(IST).year != 2027:
            raise ValueError("Invalid or duplicate 2027 fixture")
        seen.add(f["id"])
        source(f["source"])
        if a == b or a not in teams or b not in teams or f.get("home","neutral") not in ("neutral","a","b"):
            raise ValueError("Invalid fixture teams or ground")
        if f.get("toss") and f["toss"] not in ("a_bat","b_bat","a_field","b_field"):
            raise ValueError("Invalid toss")
        if f.get("xi") or f.get("toss"):
            source(f["announcement"])
        if f.get("xi"):
            if set(f["xi"]) != {a,b}:
                raise ValueError("Both confirmed XIs required")
            for team, players in f["xi"].items():
                if len(players)!=11 or len(set(players))!=11:
                    raise ValueError("Exactly 11 distinct starters per team")
                # Retain the original roster for completed fixtures after replacements.
                if not f.get("result") and not set(players).issubset(teams[team]):
                    raise ValueError("Verify the squad before adding a new starter")
        if f.get("result"):
            if f["result"] not in (a,b,"no_result") or start >= now:
                raise ValueError("Invalid or premature result")
            source(f["result_source"])
        if f.get("actual_start"):
            instant(f["actual_start"])


def connect(path=LEDGER):
    path.parent.mkdir(parents=True,exist_ok=True)
    db = sqlite3.connect(path,timeout=30)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS forecasts(
          fixture TEXT, phase TEXT, recorded TEXT NOT NULL, details TEXT NOT NULL,
          PRIMARY KEY(fixture,phase));
        CREATE TRIGGER IF NOT EXISTS immutable_update BEFORE UPDATE ON forecasts
          BEGIN SELECT RAISE(ABORT,'Forecasts are immutable'); END;
        CREATE TRIGGER IF NOT EXISTS immutable_delete BEFORE DELETE ON forecasts
          BEGIN SELECT RAISE(ABORT,'Forecasts are immutable'); END;
        CREATE TABLE IF NOT EXISTS published(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
    """)
    return db


def phase_due(f,now):
    start = instant(f["start"])
    if f.get("result") or f.get("actual_start") or f.get("suspended"):
        return None
    if not start-timedelta(hours=24) <= now < start:
        return None
    if f.get("xi"):
        return "confirmed XI"
    if f.get("toss"):
        return "toss"
    return "pre-match"


def lock(db,f,phase,probabilities,context,now):
    if phase_due(f,now) != phase:
        return False
    if not probabilities or any(not math.isfinite(p) or not 0<=p<=1 for p in probabilities.values()):
        raise ValueError("Invalid probability")
    data = dict(fixture=f, probabilities=probabilities, context=context)
    markers = "?,?,?,?" if isinstance(db, sqlite3.Connection) else "%s,%s,%s,%s"
    cursor = db.execute(f"INSERT INTO forecasts VALUES ({markers}) ON CONFLICT(fixture,phase) DO NOTHING",
                        (f["id"],phase,now.isoformat(),json.dumps(data,allow_nan=False)))
    return cursor.rowcount == 1


def entries(db):
    return [dict(id=i,phase=p,recorded=t,**json.loads(d)) for i,p,t,d in
            db.execute("SELECT * FROM forecasts ORDER BY recorded")]


def scoreboard(fixtures,records):
    by_id = {f["id"]:f for f in fixtures}
    totals = defaultdict(list)
    covered = set()
    for row in records:
        f = by_id.get(row["id"])
        row["status"] = "Waiting for result"
        if not f or (f["a"],f["b"]) != (row["fixture"]["a"],row["fixture"]["b"]):
            row["status"] = "Excluded · fixture changed"
            continue
        deadline = min(instant(f["start"]),instant(f.get("actual_start",f["start"])))
        if instant(row["recorded"]) >= deadline:
            row["status"] = "Excluded · late"
            continue
        covered.add(f["id"])
        winner = f.get("result")
        if not winner:
            continue
        if winner == "no_result":
            row["status"] = "No result"
            continue
        row["status"] = winner + " won"
        for name,p in row["probabilities"].items():
            totals[row["phase"],name].append((p,int(winner==f["a"])))
    return dict(covered=len(covered),scheduled=len(fixtures),
                missed=sum(bool(f.get("result")) and f["id"] not in covered for f in fixtures),
                scores=[dict(phase=phase,model=name,**scores(pairs))
                        for (phase,name),pairs in sorted(totals.items())])


def published(path=LEDGER, *, postgres_url=None):
    if postgres_url:
        import psycopg
        with psycopg.connect(postgres_url, connect_timeout=5) as db:
            return read_state(db)
    if path.exists():
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
            return read_state(db)
    return read_state(None)


def read_state(db):
    if db is not None:
        row = db.execute("SELECT data FROM published WHERE id=1").fetchone()
        if row:
            return json.loads(row[0])
    squads,_,_ = inputs()
    return dict(squads=squads,fixtures=[],records=[],summary=scoreboard([],[]),
                updates=[],snapshot=None,pending_cards=[],updated=None)
