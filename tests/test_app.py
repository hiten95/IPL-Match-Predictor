import unittest
from app import create_app
from src.ipl_predictor.predict import load


class AppTests(unittest.TestCase):
    def test_toss_forecasts(self):
        # Exhaustive fixture matrix. Rate limits are covered in test_web_policy.
        app = create_app()
        app.config["SUBMISSIONS_PER_MINUTE"] = 1000
        client = app.test_client()
        model = load()
        metrics = client.get("/metrics").json["post_toss"]
        self.assertAlmostEqual(metrics["seasons"]["2026"]["before"]["brier"], model.brier)
        self.assertEqual(metrics["validation"]["after"]["matches"], 468)
        teams = sorted(model.form)
        for i, a in enumerate(teams):
            for b in teams[i+1:]:
                def get(x, y, **options):
                    response = client.post("/predict", json=dict(team_a=x, team_b=y, **options))
                    self.assertEqual(response.status_code, 200)
                    return response.json
                base = get(a,b)
                self.assertIsNone(base["post_toss"])
                for side, reverse in (("a","b"),("b","a")):
                    for choice in ("bat","field"):
                        first = get(a,b,toss=side+"_"+choice)
                        swapped = get(b,a,toss=reverse+"_"+choice)["post_toss"]
                        self.assertEqual(first["probabilities"],base["probabilities"])
                        post = first["post_toss"]
                        self.assertEqual(post["winner"],a if side=="a" else b)
                        self.assertEqual(post["decision"],choice)
                        self.assertAlmostEqual(sum(post["probabilities"].values()),1)
                        self.assertAlmostEqual(post["probabilities"][a],swapped["probabilities"][a])
        a, b = teams[:2]
        for bad in ("bat",None,[],{}):
            self.assertEqual(client.post("/predict",json=dict(team_a=a,team_b=b,toss=bad)).status_code,400)
        page = client.post("/",data=dict(a=a,b=b,toss="b_field"))
        self.assertEqual(page.status_code,200)
        self.assertIn(b"After toss",page.data)
        self.assertIn(b"won the toss and chose to field",page.data)

    def test_all_fixtures_and_grounds(self):
        # Exhaustive fixture matrix. Rate limits are covered in test_web_policy.
        app = create_app()
        app.config["SUBMISSIONS_PER_MINUTE"] = 1000
        client = app.test_client()
        teams = sorted(load().form)
        for i,a in enumerate(teams):
            for b in teams[i+1:]:
                for home,reverse in (("neutral","neutral"),("a","b"),("b","a")):
                    def get(x,y,h):
                        response = client.post("/predict",json=dict(team_a=x,team_b=y,home=h))
                        self.assertEqual(response.status_code,200)
                        return response.json["experiment"]
                    first,second = get(a,b,home),get(b,a,reverse)
                    self.assertEqual(first["wins"],second["wins"])
                    self.assertEqual(len(first["forecasts"]),4)
                    for name,p in first["forecasts"].items():
                        self.assertTrue(0 <= p[a] <= 1)
                        self.assertAlmostEqual(sum(p.values()),1)
                        self.assertAlmostEqual(p[a],second["forecasts"][name][a])
        page = client.post("/",data=dict(a=teams[0],b=teams[1],home="b"))
        self.assertIn(b"Experimental forecasts",page.data)
        self.assertIn(b"Head-to-head wins",page.data)
        self.assertEqual(client.post("/predict",json=dict(team_a=teams[0],team_b=teams[1],
                                                        home="bad")).status_code,400)

    def test_json_fixture(self):
        model = load()
        a, b = "Mumbai Indians", "Chennai Super Kings"
        client = create_app().test_client()
        response = client.post("/predict", json={"team_a": a, "team_b": b})
        self.assertEqual(response.status_code, 200)
        probs = response.json["probabilities"]
        rule = response.json["five_match_rule"]
        self.assertEqual(rule, model.rule.forecast(a,b))
        self.assertAlmostEqual(sum(rule["probabilities"].values()),1)
        page = client.post("/",data=dict(a=a,b=b))
        self.assertIn(b"Five-match rule",page.data)
        self.assertIn(b"+10 pts",page.data)
        self.assertEqual(sorted(rule["elo"]["points"].values()), [-10,10])
        self.assertIn(b"Head-to-head wins",page.data)
        self.assertEqual(set(probs), {a,b})
        self.assertAlmostEqual(probs[a], model.predict(a,b))
        self.assertAlmostEqual(sum(probs.values()), 1)
        self.assertEqual(response.json["data_through"], model.cutoff)

    def test_json_validation(self):
        client = create_app().test_client()
        for payload in ([], {}, {"team_a": [], "team_b": "Mumbai Indians"},
                        {"team_a": "Mumbai Indians", "team_b": "Mumbai Indians"},
                        {"team_a": "Unknown", "team_b": "Mumbai Indians"}):
            self.assertEqual(client.post("/predict", json=payload).status_code, 400)

    def test_metrics(self):
        response = create_app().test_client().get("/metrics")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["matches"], 73)
        self.assertAlmostEqual(response.json["brier_score"], load().brier)

    def test_fixture(self):
        model = load()
        self.assertEqual(model.test_count, 73)
        a,b = list(model.form)[:2]
        self.assertAlmostEqual(model.predict(a,b) + model.predict(b,a), 1)
        client = create_app().test_client()
        self.assertEqual(client.get("/").status_code, 200)
        response = client.post("/", data={"a":a,"b":b})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Estimated win chances", response.data)
        for bad in (a, "Unknown"):
            self.assertEqual(client.post("/", data={"a":a,"b":bad}).status_code, 400)
