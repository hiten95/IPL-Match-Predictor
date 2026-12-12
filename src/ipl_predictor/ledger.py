"""Optional PostgreSQL storage for the season ledger. No server needed by default."""
from contextlib import contextmanager
from contextlib import closing
import sqlite3

from . import season


@contextmanager
def writer(path, postgres_url=None):
    if not postgres_url:
        with closing(season.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
            folder = path.parent.parent / "backups" if path == season.LEDGER else path.parent
            folder.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(folder / "season2027-latest.sqlite")) as backup:
                db.backup(backup)
        return

    import psycopg
    with psycopg.connect(postgres_url, connect_timeout=5) as db:
        db.execute("SELECT pg_advisory_xact_lock(202701)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS forecasts(
                fixture TEXT, phase TEXT, recorded TEXT NOT NULL, details TEXT NOT NULL,
                PRIMARY KEY(fixture, phase));
            CREATE TABLE IF NOT EXISTS published(
                id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
            CREATE OR REPLACE FUNCTION reject_forecast_change() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Forecasts are immutable';
            END;
            $$;
            CREATE OR REPLACE TRIGGER immutable_forecasts
            BEFORE UPDATE OR DELETE ON forecasts
            FOR EACH ROW EXECUTE FUNCTION reject_forecast_change();
        """)
        yield db


def publish(db, payload):
    marker = "?" if isinstance(db, sqlite3.Connection) else "%s"
    db.execute(f"INSERT INTO published(id,data) VALUES (1,{marker}) "
               "ON CONFLICT(id) DO UPDATE SET data=excluded.data", (payload,))
