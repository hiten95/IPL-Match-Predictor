from contextlib import closing
from datetime import timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from src.ipl_predictor import season, sync2027, cricket

A,B = "Mumbai Indians","Chennai Super Kings"
URL = "https://example.org/test-only"
START = season.instant("2027-04-10T19:30:00+05:30")
BEFORE = START-timedelta(hours=6)


def fixture():
    return dict(id="synthetic",a=A,b=B,start=START.isoformat(),source=URL)


class SeasonTests(unittest.TestCase):
    def test_deadlines_and_validity(self):
        f = fixture()
        self.assertIsNone(season.phase_due(f,START))
        self.assertIsNone(season.phase_due(f,START-timedelta(days=2)))
        self.assertEqual(season.phase_due(f,BEFORE),"pre-match")
        squads,_,ids = season.inputs()
        season.validate(squads,[f],ids,BEFORE)
        f.update(announcement=URL,xi={t:squads["teams"][t][:11] for t in (A,B)})
        season.validate(squads,[f],ids,BEFORE)
        self.assertEqual(season.phase_due(f,BEFORE),"confirmed XI")
        f["xi"][A][0]=f["xi"][A][1]
        with self.assertRaises(ValueError):
            season.validate(squads,[f],ids,BEFORE)
        with self.assertRaises(ValueError):
            season.instant("2027-04-10T12:00")

    def test_immutable_and_late(self):
        with tempfile.TemporaryDirectory() as tmp, closing(season.connect(Path(tmp)/"db")) as db:
            f=fixture()
            self.assertTrue(season.lock(db,f,"pre-match",{"Form":.6},{},BEFORE))
            self.assertFalse(season.lock(db,f,"pre-match",{"Form":.9},{},BEFORE))
            self.assertFalse(season.lock(db,f,"pre-match",{"Form":.7},{},START))
            for sql in ("DELETE FROM forecasts","UPDATE forecasts SET phase='late'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            saved=season.entries(db)
            self.assertEqual(saved[0]["probabilities"]["Form"],.6)
            f["result"]=A
            metric=season.scoreboard([f],saved)["scores"][0]
            self.assertAlmostEqual(metric["brier"],.16)
            f["actual_start"]=BEFORE.isoformat()
            self.assertEqual(season.scoreboard([f],saved)["scores"],[])

    def test_sync_lifecycle(self):
        squads,_,ids=season.inputs()
        f=fixture()
        def fake_prepare(s,fs,i):
            return [],{}, {}, lambda match: ({"Form":.5},{})
        with tempfile.TemporaryDirectory() as tmp, patch.object(season,"inputs",return_value=(squads,[f],ids)), \
             patch.object(sync2027,"prepare",side_effect=fake_prepare),patch.object(sync2027,"now") as clock:
            db=Path(tmp)/"db"
            clock.return_value=BEFORE
            sync2027.sync(db)
            sync2027.sync(db)
            f.update(toss="a_field",announcement=URL,xi={t:squads["teams"][t][:11] for t in (A,B)})
            sync2027.sync(db)
            clock.return_value=START+timedelta(hours=4)
            f.update(result=B,result_source=URL)
            summary=sync2027.sync(db)
            self.assertEqual(len(season.published(db)["records"]),2)
            self.assertEqual([r["accuracy"] for r in summary["scores"]],[.5,.5])
            self.assertEqual(summary["missed"],0)

    def test_result_updates_before_scorecard(self):
        history=cricket.History()
        sync2027.add_result(history,dict(fixture(),result=A))
        self.assertGreater(history.rating[A],history.rating[B])
        self.assertEqual(history.pairs[A,B],1)
        self.assertEqual(history.summary(A)["bat_rate"],8)

    def test_unplayed_matches_do_not_score(self):
        self.assertEqual(season.scoreboard([fixture()],[])["scores"],[])
        self.assertEqual(season.scoreboard([dict(fixture(),result="no_result")],[])["missed"],1)
