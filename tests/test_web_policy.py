import unittest
from unittest.mock import patch

from app import create_app


class PolicyTests(unittest.TestCase):
    def setUp(self):
        with patch("app.load_toss", return_value=(None, {})):
            self.app = create_app()
        self.client = self.app.test_client()

    def test_headers_and_scripts(self):
        for url in ("/evaluation", "/docs"):
            first = self.client.get(url)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.headers["X-Content-Type-Options"], "nosniff")
            policy = first.headers["Content-Security-Policy"]
            nonce = policy.split("'nonce-")[1].split("'")[0]
            self.assertIn(f'nonce="{nonce}"'.encode(), first.data)
            self.assertNotIn(nonce, self.client.get(url).headers["Content-Security-Policy"])
            self.assertIn("frame-ancestors 'none'", policy)

    def test_limits_and_expiry(self):
        self.app.config["SUBMISSIONS_PER_MINUTE"] = 2
        with patch("src.ipl_predictor.web_policy.monotonic", side_effect=[1,2,3,61]):
            self.assertEqual(self.client.post("/predict",json={}).status_code,400)
            self.assertEqual(self.client.post("/", data={}).status_code,400)
            limited = self.client.post("/predict",json={})
            self.assertEqual(limited.status_code,429)
            self.assertEqual(limited.headers["Retry-After"], "58")
            self.assertEqual(self.client.get("/openapi.json").status_code,200)
            self.assertEqual(self.client.post("/predict",json={}).status_code,400)

    def test_validation_before_model(self):
        with patch("app.load") as load:
            for kw in ({"home":[]},{"toss":None},{"unexpected":1}):
                r = self.client.post("/predict",json=dict(team_a="Mumbai Indians",
                    team_b="Chennai Super Kings", **kw))
                self.assertEqual(r.status_code,400)
                self.assertIn("error",r.json)
            r = self.client.post("/predict",json={"extra":"x"*8192})
            self.assertEqual(r.status_code,413)
            self.assertEqual(r.headers["Cache-Control"],"no-store")
            load.assert_not_called()

    def test_internal_error(self):
        with patch("app.season.published", side_effect=RuntimeError("private detail")), \
             self.assertLogs(self.app.logger, level="ERROR"):
            r = self.client.get("/api/season/2027")
        self.assertEqual(r.status_code,500)
        self.assertNotIn(b"private detail", r.data)
        self.assertIn("error",r.json)
