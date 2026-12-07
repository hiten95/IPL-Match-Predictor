import unittest
from collections import Counter
from dataclasses import replace

from src.ipl_predictor.cricket import Game, History, NAMES, build, parse_game
from src.ipl_predictor.experiment import compare

A, B = "Mumbai Indians", "Chennai Super Kings"


def match(day, winner=A):
    return Game(day,day,A,B,"Wankhede Stadium",winner,{A:["p"],B:["q"]},
                {A:Counter(runs=200,faced=120),B:Counter(conceded=200,bowled=120)},
                {"p":Counter(runs=60,faced=30)})


class CricketTests(unittest.TestCase):
    def test_cold_start_and_home(self):
        h = History()
        self.assertTrue(all(v == 0 for v in h.vector(A,B,"Unknown")))
        self.assertEqual(h.vector(A,B,"Wankhede Stadium")[3],1)
        self.assertEqual(h.vector(A,B,"MA Chidambaram Stadium")[3],-1)

    def test_delayed_results_and_same_day(self):
        first = replace(match("2020-01-01"),end="2020-01-02")
        second = match("2020-01-02")
        third = match("2020-01-03")
        rows,_ = build([first,second,second,third])
        self.assertEqual(rows[0][1],rows[1][1])
        self.assertEqual(rows[1][1],rows[2][1])
        self.assertGreater(rows[3][1][2],0)
        changed = replace(second,winner=B,squads={A:[],B:[]},players={})
        other,_ = build([first,changed,second,third])
        self.assertEqual(rows[2][1],other[2][1])
        self.assertNotEqual(rows[3][1],other[3][1])

    def test_window_and_symmetry(self):
        h = History()
        h.update(match("2009",B))
        for _ in range(10):
            h.update(match("2010"))
        self.assertEqual(h.summary(A)["form10"],1)
        self.assertGreater(h.summary(A)["player_bat"],h.summary(B)["player_bat"])
        self.assertEqual(h.vector(A,B,"Wankhede"),tuple(-x for x in h.vector(B,A,"Wankhede")))
        self.assertAlmostEqual(h.vector(A,B,"")[NAMES.index("h2h")],9/15)
        with self.assertRaises(ValueError):
            build([match("2010"),match("2009")])

    def test_delivery_accounting(self):
        info = dict(dates=["2019"],registry={"people":{"bat":"p","bowl":"q"}},
                    players={A:["bat"],B:["bowl"]})
        def ball(total,bat,extras,kind):
            return dict(batter="bat",bowler="bowl",runs=dict(total=total,batter=bat),
                        extras=extras,wickets=[dict(kind=kind)] if kind else [])
        innings = dict(team=A,overs=[dict(deliveries=[
            ball(1,0,{"wides":1},None),ball(5,4,{"noballs":1},None),
            ball(1,0,{"legbyes":1},"run out"),ball(0,0,{},"caught")])])
        g = parse_game(dict(info=info,innings=[innings,dict(innings,super_over=True)]),A,B,"",A)
        self.assertEqual(g.teams[A],Counter(runs=7,faced=2,lost=2))
        self.assertEqual(g.players["q"],Counter(conceded=6,bowled=2,taken=1))
        self.assertEqual(g.players["p"]["faced"],3)

    def test_serving_reverses_home_and_wins(self):
        data = dict(config=["Forest"],features=[],test={},teams={A:{},B:{}},
                    pairs={B+"|"+A:dict(wins=[2,4],probabilities=[.3,.5,.6])})
        first = compare(data,A,B,"a")
        second = compare(data,B,A,"b")
        self.assertEqual(first["wins"][A],4)
        self.assertAlmostEqual(first["probabilities"][A],.7)
        self.assertAlmostEqual(first["probabilities"][B],second["probabilities"][B])
        self.assertIsNone(compare(None,A,B,"neutral"))
        with self.assertRaises(ValueError):
            compare(data,A,B,[])
