from gzip import decompress
from unittest import TestCase
from unittest.mock import patch
from app import create_app
from src.ipl_predictor import season
from src.ipl_predictor.dataset import ROOT


class PerformanceTests(TestCase):
    def setUp(self):
        with patch("app.load_toss", return_value=(None, {})):
            self.client = create_app().test_client()

    def test_logo_encodings(self):
        path = "/static/logos/2880.svg"
        raw = (ROOT / path[1:]).read_bytes()
        compressed = self.client.get(path, headers={"Accept-Encoding":"gzip"})
        self.assertEqual(decompress(compressed.data), raw)
        self.assertLess(len(compressed.data), len(raw))
        self.assertIn("Accept-Encoding", compressed.vary)
        plain = self.client.get(path, headers={"Accept-Encoding":"gzip;q=0"})
        self.assertEqual(plain.data, raw)
        self.assertNotEqual(plain.get_etag(), compressed.get_etag())
        self.assertIn("app;dur=", plain.headers["Server-Timing"])

    def test_revalidate_and_refresh(self):
        state = season.read_state(None)
        with patch("app.season.published", return_value=state) as read, \
             patch("app.performance.ledger_version", return_value=1) as stamp:
            url = "/api/season/2027"
            first = self.client.get(url)
            headers = {"If-None-Match":first.headers["ETag"]}
            self.assertEqual(self.client.get(url,headers=headers).status_code,304)
            self.assertEqual(self.client.get(url).data, first.data)
            read.assert_called_once()
            read.return_value = dict(state, pending_cards=["test"])
            stamp.return_value = 2
            updated = self.client.get(url, headers=headers)
            self.assertEqual(updated.status_code,200)
            self.assertEqual(updated.json["pending_cards"],["test"])
            self.assertEqual(read.call_count,2)
