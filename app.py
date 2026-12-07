from flask import Flask, render_template, request
from src.ipl_predictor.predict import load


def create_app():
    app = Flask(__name__)
    model = load()
    teams = sorted(model.form)

    @app.post("/predict")
    def predict():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not all(isinstance(payload.get(k), str)
                                                    for k in ("team_a", "team_b")):
            return {"error": "Send a JSON object with team_a and team_b as team names."}, 400
        a, b = payload["team_a"], payload["team_b"]
        try:
            p = model.predict(a, b)
        except ValueError as exc:
            return {"error": str(exc), "available_teams": teams}, 400
        q = model.strength_prediction(a,b)
        return {"probabilities": {a: p, b: 1-p}, "last_20_estimate": {a:q,b:1-q}, "data_through": model.cutoff}

    @app.get("/metrics")
    def metrics():
        return {"model": "last-five form", "test_season": 2026,
                "matches": model.test_count, "brier_score": model.brier,
                "last_20_brier": model.strength_scores,
                "even_chance_brier_score": 0.25, "lower_is_better": True}

    @app.route("/", methods=["GET", "POST"])
    def index():
        a = request.form.get("a", teams[0])
        b = request.form.get("b", teams[1])
        p = error = None
        if request.method == "POST":
            try:
                p = model.predict(a, b)
            except ValueError as exc:
                error = str(exc)
        return render_template("fixture.html", **dict(teams=teams, a=a, b=b, model=model,
                                                     p=p, error=error)), 400 if error else 200

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5050)
