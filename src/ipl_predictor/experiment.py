"""Serve precomputed forecasts without requiring ML packages in Flask."""
import json
from .dataset import ROOT


def snapshot(cutoff):
    path = ROOT / "model_snapshot.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf8"))
    return data if data["cutoff"] == cutoff else None


def compare(data, a, b, home):
    if home not in ("neutral","a","b"):
        raise ValueError("home must be neutral, a or b.")
    if not data:
        return None
    pair = data["pairs"]["|".join(sorted((a,b)))]
    direction = 1 if a < b else -1
    offset = {"neutral":0,"a":1,"b":-1}[home]*direction
    def oriented(values):
        p = values[1+offset]
        if direction < 0:
            p = 1-p
        return {a:p,b:1-p}
    return dict(model=data["config"][0],features=data["features"],test=data["test"],
                probabilities=oriented(pair["probabilities"]),home=home,
                forecasts={k:oriented(v) for k,v in pair.get("forecasts",{}).items()},
                wins=dict(zip((a,b),pair["wins"][::direction])),
                stats={t:data["teams"][t] for t in (a,b)})
