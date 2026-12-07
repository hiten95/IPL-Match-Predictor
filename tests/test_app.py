import unittest
from app import create_app
from src.ipl_predictor.predict import load


class AppTests(unittest.TestCase):
    def test_json_fixture(self):
        model = load()
        a, b = "Mumbai Indians", "Chennai Super Kings"
        client = create_app().test_client()
        response = client.post("/predict", json={"team_a": a, "team_b": b})
        self.assertEqual(response.status_code, 200)
        probs = response.json["probabilities"]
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
