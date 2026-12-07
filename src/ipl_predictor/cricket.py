"""Pre-match differences. Only completed earlier matches can update history."""
from collections import Counter, defaultdict, deque
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3

from .dataset import ALIASES, DATABASE, ROOT, VENUE_ALIASES

HOME = {
    "Chennai Super Kings": ("MA Chidambaram",),
    "Delhi Capitals": ("Arun Jaitley",),
    "Gujarat Titans": ("Narendra Modi",),
    "Kolkata Knight Riders": ("Eden Gardens",),
    "Lucknow Super Giants": ("Bharat Ratna",),
    "Mumbai Indians": ("Wankhede",),
    "Punjab Kings": ("Punjab Cricket Association", "Maharaja Yadavindra"),
    "Rajasthan Royals": ("Sawai Mansingh",),
    "Royal Challengers Bengaluru": ("M Chinnaswamy",),
    "Sunrisers Hyderabad": ("Rajiv Gandhi",),
}
NAMES = ("form5", "form10", "h2h", "home", "bat_rate", "wickets_lost",
         "economy", "wickets_taken", "player_bat", "player_bowl", "elo")
NON_BOWLER = {"run out", "retired hurt", "retired out", "obstructing the field",
              "timed out", "handled the ball"}
NON_DISMISSAL = {"retired hurt", "absent hurt"}


@dataclass
class Game:
    start: str
    end: str
    a: str
    b: str
    venue: str
    winner: str
    squads: dict
    teams: dict
    players: dict


def parse_game(raw, a, b, venue, winner):
    info = raw["info"]
    ids = info["registry"]["people"]
    squads = {ALIASES.get(t, t): [ids[p] for p in names]
              for t, names in info["players"].items()}
    teams = {a: Counter(), b: Counter()}
    players = defaultdict(Counter)
    for innings in raw["innings"]:
        if innings.get("super_over"):
            continue
        bat = ALIASES.get(innings["team"], innings["team"])
        bowl = b if bat == a else a
        for over in innings["overs"]:
            for d in over["deliveries"]:
                extras = d.get("extras", {})
                legal = int("wides" not in extras and "noballs" not in extras)
                kinds = [w["kind"] for w in d.get("wickets", [])]
                lost = sum(k not in NON_DISMISSAL for k in kinds)
                taken = sum(k not in NON_BOWLER | NON_DISMISSAL for k in kinds)
                runs = d["runs"]
                charged = runs["batter"] + extras.get("wides", 0) + extras.get("noballs", 0)
                teams[bat].update(runs=runs["total"], faced=legal, lost=lost)
                teams[bowl].update(conceded=charged, bowled=legal, taken=taken)
                players[ids[d["batter"]]].update(runs=runs["batter"], faced=int("wides" not in extras))
                players[ids[d["bowler"]]].update(conceded=charged, bowled=legal, taken=taken)
    return Game(min(info["dates"]), max(info["dates"]), a, b, venue, winner,
                squads, teams, players)


def games():
    paths = {p.stem: p for p in (ROOT / "data/raw/ipl_json").rglob("*.json")}
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        for mid, date, a, b, venue, winner in db.execute("""
            SELECT match_id, match_date, team_a, team_b, venue, Winner
            FROM season_split ORDER BY match_date, match_id"""):
            if mid not in paths:
                raise FileNotFoundError(f"Missing Cricsheet match {mid}. See README setup.")
            game = parse_game(json.loads(paths[mid].read_text(encoding="utf8")), a,b,venue,winner)
            if game.start != date or set(game.squads) != {a,b}:
                raise ValueError(f"Rebuild the database. Match {mid} differs from the source.")
            yield game


class History:
    def __init__(self):
        self.recent = defaultdict(lambda: deque(maxlen=10))
        self.pairs = Counter()
        self.squad = {}
        self.players = defaultdict(lambda: deque(maxlen=20))
        self.rating = defaultdict(lambda: 1500.)

    def update(self, g):
        expected = 1 / (1 + 10 ** ((self.rating[g.b]-self.rating[g.a])/400))
        delta = 20 * (int(g.winner == g.a) - expected)
        self.rating[g.a] += delta
        self.rating[g.b] -= delta
        for t, other in ((g.a,g.b), (g.b,g.a)):
            win = int(t == g.winner)
            self.pairs[t,other] += win
            self.recent[t].append((win,g.teams[t]))
            self.squad[t] = g.squads[t]
        for p in set(g.players).union(*g.squads.values()):
            self.players[p].append(g.players.get(p, Counter()))

    def summary(self, t):
        recent = list(self.recent[t])
        def form(n):
            return .5 + sum(w-.5 for w,_ in recent[-n:])/n
        team = sum((s for _,s in recent), Counter())
        squad = sum((s for p in self.squad.get(t,[]) for s in self.players[p]), Counter())
        # Fixed neutral priors stabilize short histories. Player bowling includes
        # a wicket bonus of 15 runs, centered at one wicket per 20 balls.
        return dict(form5=form(5), form10=form(10),
                    bat_rate=6*(team["runs"]+160)/(team["faced"]+120),
                    wickets_lost=120*(team["lost"]+6)/(team["faced"]+120),
                    economy=6*(team["conceded"]+160)/(team["bowled"]+120),
                    wickets_taken=120*(team["taken"]+6)/(team["bowled"]+120),
                    player_bat=100*(squad["runs"]+160)/(squad["faced"]+120),
                    player_bowl=(15*squad["taken"]-squad["conceded"]-70)/(squad["bowled"]+120),
                    elo=self.rating[t])

    def vector(self, a, b, venue):
        if a == b:
            raise ValueError("Choose different teams")
        first, second = self.summary(a), self.summary(b)
        diff = {k: first[k]-second[k] for k in first}
        wins, losses = self.pairs[a,b], self.pairs[b,a]
        diff["h2h"] = (wins-losses)/(wins+losses+4)
        ground = VENUE_ALIASES.get(venue,venue)
        diff["home"] = int(ground.startswith(HOME.get(a,()))) - int(ground.startswith(HOME.get(b,())))
        return tuple(diff[k] for k in NAMES)


def build(matches):
    history, pending, rows = History(), [], []
    previous = ""
    for g in matches:
        if g.start < previous or g.end < g.start:
            raise ValueError("Invalid chronological order")
        previous = g.start
        pending.sort(key=lambda m: m.end)
        while pending and pending[0].end < g.start:
            history.update(pending.pop(0))
        rows.append((int(g.start[:4]), history.vector(g.a,g.b,g.venue), int(g.winner == g.a)))
        pending.append(g)
    for g in sorted(pending, key=lambda m:m.end):
        history.update(g)
    return rows, history
