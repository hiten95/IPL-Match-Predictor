from datetime import date
from functools import lru_cache
import json
from flask import Flask, render_template, request
from src.ipl_predictor import season, api_docs, performance, web_policy
from src.ipl_predictor.dataset import ROOT
from src.ipl_predictor.predict import load
from src.ipl_predictor.experiment import compare, snapshot
from src.ipl_predictor.toss import load as load_toss


def create_app():
    app = Flask(__name__)
    performance.install(app)
    web_policy.install(app)
    app.jinja_env.globals["clubs"] = {
        # Logo ID, scoreboard abbreviation, chart colour
        "Chennai Super Kings": ("1622", "CSK", "#ffcc35"),
        "Delhi Capitals": ("1396", "DC", "#3461db"),
        "Gujarat Titans": ("2879", "GT", "#568eac"),
        "Kolkata Knight Riders": ("1873", "KKR", "#9664dc"),
        "Lucknow Super Giants": ("2880", "LSG", "#36c6d7"),
        "Mumbai Indians": ("1854", "MI", "#338bff"),
        "Punjab Kings": ("2040", "PBKS", "#ed474d"),
        "Rajasthan Royals": ("1558", "RR", "#f166b4"),
        "Royal Challengers Bengaluru": ("2138", "RCB", "#c32f47"),
        "Sunrisers Hyderabad": ("1153", "SRH", "#ff842f"),
    }
    app.jinja_env.filters["match_date"] = lambda value: date.fromisoformat(str(value)).strftime("%d %b %Y").lstrip("0")
    teams = sorted(season.TEAMS_2027)
    api_docs.register(app, teams)
    toss_model, toss_report = load_toss()
    training = json.loads(season.read(ROOT / "recency_results.json"))

    @lru_cache(maxsize=2)
    def current(updates):
        return load(updates)

    def revision():
        return performance.ledger_version(season.LEDGER)

    @lru_cache(maxsize=2)
    def published(key, reader):
        return reader()

    def state_now():
        return published(revision(), season.published)

    @lru_cache(maxsize=2)
    def experiment_for(cutoff, stamp):
        return snapshot(cutoff)

    @lru_cache(maxsize=2)
    def report(name):
        return json.loads((ROOT / "static" / name).read_text(encoding="utf8"))

    def live():
        state = state_now()
        model = current(tuple(map(tuple,state["updates"])))
        return model, state["snapshot"] or experiment_for(model.cutoff, performance.version(ROOT / "model_snapshot.json")), state

    @app.get("/monitoring")
    def monitoring():
        reports = report("monitoring.json").copy()
        latest = (state_now().get("snapshot") or {}).get("monitoring")
        if latest:
            reports["2027"] = latest
        year = request.args.get("year")
        if year not in reports:
            year = max(reports)
        return render_template("monitoring.html", reports=reports, report=reports[year])

    @app.get("/evaluation")
    def evaluation():
        data = report("evaluation.json")
        selected = request.args.get("model", "Logistic")
        if selected not in data:
            selected = "Logistic"
        return render_template("evaluation.html", data=data, selected=selected, m=data[selected])

    @app.get("/season/2027")
    def dashboard():
        state = state_now()
        return render_template("season.html",state=state,training=training)

    @app.get("/api/season/2027")
    @performance.public_json(app, revision)
    def season_data():
        state = state_now()
        return {**{k:v for k,v in state.items() if k!="snapshot"},"training":training}

    @app.post("/predict")
    def predict():
        try:
            payload = request.get_json(silent=True)
        except RecursionError:
            return {"error": "JSON nesting is too deep."}, 400
        error = web_policy.validate(payload, teams)
        if error:
            return {"error": error, "available_teams": teams}, 400
        a, b = payload["team_a"], payload["team_b"]
        model,experiment,state = live()
        try:
            p = model.predict(a, b)
            extra = compare(experiment, a, b, payload.get("home", "neutral"))
            post = toss_model.forecast(a, b, model.form, payload.get("toss", "unknown"))
        except ValueError:
            return {"error": "Unable to compare those teams.", "available_teams": teams}, 400
        q = model.strength_prediction(a,b)
        return {"probabilities": {a: p, b: 1-p}, "last_20_estimate": {a:q,b:1-q},
                "five_match_rule": model.rule.forecast(a, b),
                "experiment": extra, "post_toss": post, "data_through": model.cutoff,
                "pending_scorecards":state["pending_cards"]}

    @app.get("/metrics")
    @performance.public_json(app, lambda: (revision(), performance.version(ROOT / "model_snapshot.json")))
    def metrics():
        model,experiment,state = live()
        return {"model": "last-five form", "test_season": 2026,
                "training":training["serving"],"prospective_2027":state["summary"],
                "experimental_model": experiment["test"] if experiment else None,
                "post_toss": toss_report,
                "five_match_rule": model.rule_scores,
                "matches": model.test_count, "brier_score": model.brier,
                "last_20_brier": model.strength_scores,
                "even_chance_brier_score": 0.25, "lower_is_better": True}

    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "POST":
            form = request.form
            error = web_policy.validate(form.to_dict(), teams, "a", "b")
            if error or any(len(form.getlist(k)) != 1 for k in form):
                return app.response_class(error or "Repeated form field.", status=400, mimetype="text/plain")
        model,experiment,state = live()
        a = request.form.get("a", "Mumbai Indians")
        b = request.form.get("b", "Chennai Super Kings")
        home = request.form.get("home", "neutral")
        toss = request.form.get("toss", "unknown")
        p = error = extra = post = None
        try:
            if a not in teams or b not in teams:
                raise ValueError("Choose two teams from the 2027 season.")
            p = model.predict(a, b)
            extra = compare(experiment, a, b, home)
            post = toss_model.forecast(a, b, model.form, toss)
        except ValueError:
            p = None
            error = "Unable to compare those teams."
        return render_template("fixture.html", **dict(teams=teams, a=a, b=b, model=model,
                                                     p=p, error=error, extra=extra, home=home,
                                                     rule=model.rule.forecast(a,b) if p is not None else None,
                                                     toss=toss, post=post, report=toss_report,
                                                     state=state,experiment=experiment)), 400 if error else 200

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5050)
