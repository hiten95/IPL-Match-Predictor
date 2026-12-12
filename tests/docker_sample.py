"""Synthetic inputs for the Docker smoke test in an empty CI checkout."""
import json
from pathlib import Path


def main():
    folder = Path("data/raw/ipl_json")
    # Refuse to mix synthetic matches with real input or an existing ledger.
    if Path("data/processed").exists():
        raise FileExistsError("Use an empty test checkout")
    folder.mkdir(parents=True, exist_ok=False)
    teams = ["Mumbai Indians", "Chennai Super Kings"]
    for year in range(2018, 2027):
        for day, decision in enumerate(("bat", "field"), 1):
            date = f"{year}-04-{day:02d}"
            info = {
                "teams": teams, "dates": [date], "venue": "Test ground",
                "toss": {"winner": teams[0], "decision": decision},
                "outcome": {"winner": teams[day % 2]},
            }
            (folder / f"{date}.json").write_text(json.dumps({"info": info}), encoding="utf8")


if __name__ == "__main__":
    main()
