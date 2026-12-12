"""Publish verified season updates and lock eligible forecasts using the system clock."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json

from . import ledger, cricket, experiment, predict, season, toss
from .dataset import ROOT, ALIASES, VENUE_ALIASES


def now():
    return datetime.now(timezone.utc)


def completed(fixtures):
    return sorted((f for f in fixtures if f.get("result") in (f["a"],f["b"])),
                  key=lambda f: season.instant(f["start"]))


def date(f):
    return season.instant(f["start"]).astimezone(season.IST).date().isoformat()


def card_path(f):
    name = str(f["cricsheet_id"])
    if not name.isdigit():
        raise ValueError("Use a numeric Cricsheet match ID")
    return ROOT / "data/raw/ipl_json" / (name+".json")


def add_result(history,f):
    a,b,winner = f["a"],f["b"],f["result"]
    if f.get("cricsheet_id"):
        raw = json.loads(season.read(card_path(f)))
        info = raw["info"]
        outcome = info["outcome"]
        actual = outcome.get("winner") or outcome.get("eliminator") or outcome.get("bowl_out")
        if date(f) not in info["dates"] or ALIASES.get(actual,actual) != winner:
            raise ValueError("Scorecard date or winner mismatch")
        g = cricket.parse_game(raw,a,b,VENUE_ALIASES.get(info["venue"],info["venue"]),winner)
        if set(g.squads)!={a,b}:
            raise ValueError("Scorecard teams mismatch")
    else:
        # Update wins immediately. Empty counters contribute no invented deliveries.
        g = cricket.Game(date(f),date(f),a,b,"",winner,{a:[],b:[]},{a:Counter(),b:Counter()},{})
    history.update(g)
    return g


def player_keys(players,ids):
    # Unmatched players have no historical observations. Never guess by surname.
    return [ids.get(p,"unmapped:"+p) for p in players]


def lineup_prediction(history, model, config, f, ids):
    import numpy as np
    from . import compare
    a,b = f["a"],f["b"]
    previous = history.squad.copy()
    try:
        for team in (a,b):
            history.squad[team] = player_keys(f["xi"][team],ids)
        vector = np.asarray([history.vector(a,b,"")],dtype=float)
        vector[0,cricket.NAMES.index("home")] = {"neutral":0,"a":1,"b":-1}[f.get("home","neutral")]
        return float(compare.predict(model,config,vector)[0])
    finally:
        history.squad = previous


def prepare(squads,fixtures,ids):
    from . import compare
    import numpy as np
    matches = list(cricket.games())
    rows,history = cricket.build(matches)
    if not rows or max(r[0] for r in rows)!=2026:
        raise ValueError("Expected training seasons ending in 2026")
    results = completed(fixtures)
    new_games = [add_result(history, f) for f in results]
    for team,players in squads["teams"].items():
        history.squad[team] = player_keys(players,ids)
    updates = [(date(f),f["a"],f["b"],f["result"],"live") for f in results]
    form = predict.load(updates)
    toss_model,_ = toss.load()
    report = json.loads(season.read(ROOT/"model_results.json"))
    snapshot = compare.export(history,rows,report,form.cutoff)
    from .monitoring import compare as drift_report
    if results:
        # Rebuild with the same date boundary used in historical evaluation.
        combined, _ = cricket.build(matches + new_games)
        current = [list(x) for _, x, _ in combined[len(matches):]]
        for vector, fixture in zip(current, results):
            if not fixture.get("cricsheet_id"):
                vector[cricket.NAMES.index("home")] = {"neutral":0,"a":1,"b":-1}[fixture.get("home","neutral")]
        snapshot["monitoring"] = drift_report(
            [x for year,x,_ in rows if 2024 <= year <= 2026], current, 2027,
            sum(not f.get("cricsheet_id") for f in results))
    config = snapshot["configs"]["All features"]
    _,x,y = map(np.asarray,zip(*rows))
    lineup_model = compare.train(config,x,y)
    missing = {team:[p for p in names if not history.players.get(ids.get(p))]
               for team,names in squads["teams"].items()}

    def forecast(f):
        a,b = f["a"],f["b"]
        extra = experiment.compare(snapshot,a,b,f.get("home","neutral"))
        probs = {k:v[a] for k,v in extra["forecasts"].items()}
        probs.update({"Five-match rule":form.rule.forecast(a,b)["probabilities"][a],
                      "Form":form.predict(a,b),"Last 20":form.strength_prediction(a,b),
                      "Even split":.5})
        if f.get("toss"):
            probs["Toss"] = toss_model.forecast(a,b,form.form,f["toss"])["probabilities"][a]
        if f.get("xi"):
            probs["Confirmed XI"] = lineup_prediction(history,lineup_model,config,f,ids)
        context = dict(training_end=2026,training_matches=len(rows),weighting="equal",
                       through=form.cutoff,results=[g["id"] for g in results],
                       pending_cards=[g["id"] for g in results if not g.get("cricsheet_id")],
                       rosters={t:squads["teams"][t] for t in (a,b)},
                       squad_source=squads["source"],missing={t:missing[t] for t in (a,b)})
        return probs,context
    return updates,snapshot,missing,forecast


def sync(path=season.LEDGER, *, postgres_url=None):
    squads,fixtures,ids = season.inputs()
    season.validate(squads,fixtures,ids,now())
    fixtures.sort(key=lambda f:season.instant(f["start"]))
    fingerprint = sha256(json.dumps([squads,fixtures,ids],sort_keys=True).encode())
    for f in completed(fixtures):
        if f.get("cricsheet_id"):
            fingerprint.update(card_path(f).read_bytes())
    for name in ("model_results.json","recency_results.json","model_snapshot.json"):
        fingerprint.update((ROOT/name).read_bytes())
    signature = fingerprint.hexdigest()
    with ledger.writer(path, postgres_url) as db:
        previous = season.read_state(db)
        recorded = {(r["id"],r["phase"]) for r in season.entries(db)}
        due = [(f,phase) for f in fixtures if (phase:=season.phase_due(f,now()))
               and (f["id"],phase) not in recorded]
        if previous.get("signature")==signature and not due:
            return previous["summary"]
        known = {f["id"]:f for f in fixtures}
        for old in previous["fixtures"]:
            f = known.get(old["id"])
            if not f or (old["a"],old["b"])!=(f["a"],f["b"]):
                raise ValueError("Keep existing fixture IDs and team order")
            if old.get("result") and old["result"]!=f.get("result"):
                raise ValueError("Published result changed. Reconcile the source before proceeding.")
        updates,snapshot,missing,forecast = prepare(squads,fixtures,ids)
        for f,phase in due:
            probs,context = forecast(f)
            context["input_digest"] = signature
            season.lock(db,f,phase,probs,context,now())
        records = season.entries(db)
        summary = season.scoreboard(fixtures,records)
        state = dict(signature=signature,updated=now().isoformat(),squads=squads,
                     fixtures=fixtures,records=records,summary=summary,updates=updates,
                     snapshot=snapshot,missing=missing,
                     pending_cards=[f["id"] for f in completed(fixtures) if not f.get("cricsheet_id")])
        ledger.publish(db, json.dumps(state,allow_nan=False))
        return summary


if __name__ == "__main__":
    print(json.dumps(sync(),indent=2))
