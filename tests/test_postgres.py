"""Exercise only the disposable PostgreSQL service supplied by CI."""
import os
import unittest
from unittest.mock import patch

from test_season import BEFORE, START, B, URL, fixture
from src.ipl_predictor import ledger, season, sync2027


@unittest.skipUnless(os.getenv("IPL_CI_POSTGRES"), "Requires the CI database")
class PostgresLedger(unittest.TestCase):
    def test_lifecycle(self):
        import psycopg
        url = os.environ["IPL_CI_POSTGRES"]
        self.assertEqual(psycopg.conninfo.conninfo_to_dict(url)["dbname"], "ipl_ci")
        squads, _, ids = season.inputs()
        f = fixture()
        prepared = ([], {}, {}, lambda match: ({"Form": .5}, {}))
        with patch.object(season, "inputs", return_value=(squads, [f], ids)), \
             patch.object(sync2027, "prepare", return_value=prepared), \
             patch.object(sync2027, "now", return_value=BEFORE) as clock:
            sync2027.sync(postgres_url=url)
            sync2027.sync(postgres_url=url)
            original = season.published(postgres_url=url)
            self.assertEqual(len(original["records"]), 1)
            with self.assertRaisesRegex(RuntimeError, "abort"):
                with ledger.writer(None, url) as db:
                    ledger.publish(db, "{}")
                    raise RuntimeError("abort")
            self.assertEqual(season.published(postgres_url=url), original)
            with ledger.writer(None, url) as db:
                self.assertFalse(season.lock(db, f, "pre-match", {"Form": .9}, {}, BEFORE))
            for sql in ("DELETE FROM forecasts", "UPDATE forecasts SET recorded='late'"):
                with self.assertRaisesRegex(psycopg.errors.RaiseException, "immutable"):
                    with psycopg.connect(url) as db:
                        db.execute(sql)
            clock.return_value = START + season.timedelta(hours=4)
            f.update(result=B, result_source=URL)
            sync2027.sync(postgres_url=url)
            state = season.published(postgres_url=url)
            self.assertEqual(state["summary"]["scores"][0]["accuracy"], .5)
            self.assertEqual(state["records"][0]["probabilities"], {"Form": .5})
