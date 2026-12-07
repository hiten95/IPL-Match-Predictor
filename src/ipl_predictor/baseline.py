"""Evaluate a post-toss probability against an even chance on validation data."""
import sqlite3
from contextlib import closing
from .dataset import DATABASE


def evaluate(db):
    query = "SELECT count(*), sum(Winner = toss_winner) FROM season_split WHERE split = ?"
    train, wins = db.execute(query, ("train",)).fetchone()
    valid, actual = db.execute(query, ("validation",)).fetchone()
    if not train or not valid:
        raise ValueError("Both training and validation matches are required.")
    p = wins / train
    score = (actual * (1 - p)**2 + (valid - actual) * p**2) / valid
    return train, wins, valid, actual, score


if __name__ == "__main__":
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        train, wins, valid, actual, score = evaluate(db)
    print(f"Training: toss winners won {wins}/{train} matches ({wins/train:.2%}).")
    print(f"Validation: toss winners won {actual}/{valid} matches.")
    print(f"Brier score (lower is better): toss baseline {score:.5f}, even chance 0.25000")
