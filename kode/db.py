"""To adskilte PostgreSQL-databaser: spritbeholdning og video.

Forbindelse styres med miljøvariabler:
  PG_HOST (localhost), PG_PORT (5432), PG_USER (postgres), PG_PASS,
  PG_DB_INVENTORY (inventory), PG_DB_VIDEO (video)
"""
import os
from contextlib import closing

import psycopg2

PG = dict(
    host=os.getenv("PG_HOST", "localhost"),
    port=int(os.getenv("PG_PORT", "5432")),
    user=os.getenv("PG_USER", "postgres"),
    password=os.getenv("PG_PASS", ""),
)
INV_DB = os.getenv("PG_DB_INVENTORY", "inventory")
VID_DB = os.getenv("PG_DB_VIDEO", "video")


def _conn(dbname):
    return psycopg2.connect(dbname=dbname, connect_timeout=5, **PG)


def init(capacity_ml=500.0):
    with closing(_conn(INV_DB)) as c, c, c.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS stock(
            id          INTEGER PRIMARY KEY CHECK (id = 1),
            ml_left     DOUBLE PRECISION NOT NULL,
            capacity_ml DOUBLE PRECISION NOT NULL);
        CREATE TABLE IF NOT EXISTS events(
            id       BIGSERIAL PRIMARY KEY,
            ts       TIMESTAMPTZ NOT NULL DEFAULT now(),
            kind     TEXT NOT NULL CHECK (kind IN ('dispense','refill','supply')),
            ml       DOUBLE PRECISION,
            ml_left  DOUBLE PRECISION,
            supply_v DOUBLE PRECISION);
        CREATE INDEX IF NOT EXISTS events_ts_idx ON events(ts);
        """)
        cur.execute("INSERT INTO stock VALUES (1, %s, %s) ON CONFLICT (id) DO NOTHING",
                    (capacity_ml, capacity_ml))
    with closing(_conn(VID_DB)) as c, c, c.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions(
            id                BIGSERIAL PRIMARY KEY,
            ts_start          TIMESTAMPTZ NOT NULL DEFAULT now(),
            ts_end            TIMESTAMPTZ,
            dispense_event_id BIGINT,           -- reference til inventory.events.id
            rub_seconds       DOUBLE PRECISION,
            approved          BOOLEAN,
            file_path         TEXT);
        CREATE INDEX IF NOT EXISTS sessions_ts_idx ON sessions(ts_start);
        """)


# ---------- Spritbeholdning ----------
def log_dispense(ml):
    """Returnerer (event_id, ml_left). Opdatering og log sker i én transaktion."""
    with closing(_conn(INV_DB)) as c, c, c.cursor() as cur:
        cur.execute("UPDATE stock SET ml_left = GREATEST(0, ml_left - %s) "
                    "WHERE id = 1 RETURNING ml_left", (ml,))
        left = cur.fetchone()[0]
        cur.execute("INSERT INTO events(kind, ml, ml_left) VALUES ('dispense', %s, %s) "
                    "RETURNING id", (ml, left))
        return cur.fetchone()[0], left


def refill():
    with closing(_conn(INV_DB)) as c, c, c.cursor() as cur:
        cur.execute("UPDATE stock SET ml_left = capacity_ml WHERE id = 1 "
                    "RETURNING capacity_ml")
        cap = cur.fetchone()[0]
        cur.execute("INSERT INTO events(kind, ml, ml_left) VALUES ('refill', %s, %s)",
                    (cap, cap))


def log_supply(volts):
    with closing(_conn(INV_DB)) as c, c, c.cursor() as cur:
        cur.execute("INSERT INTO events(kind, supply_v) VALUES ('supply', %s)", (volts,))


def ml_left():
    with closing(_conn(INV_DB)) as c, c.cursor() as cur:
        cur.execute("SELECT ml_left FROM stock WHERE id = 1")
        return cur.fetchone()[0]


# ---------- Video ----------
def start_session(dispense_event_id, file_path):
    with closing(_conn(VID_DB)) as c, c, c.cursor() as cur:
        cur.execute("INSERT INTO sessions(dispense_event_id, file_path) VALUES (%s, %s) "
                    "RETURNING id", (dispense_event_id, file_path))
        return cur.fetchone()[0]


def end_session(session_id, rub_seconds, approved):
    with closing(_conn(VID_DB)) as c, c, c.cursor() as cur:
        cur.execute("UPDATE sessions SET ts_end = now(), rub_seconds = %s, approved = %s "
                    "WHERE id = %s", (rub_seconds, bool(approved), session_id))