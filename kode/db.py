"""PostgreSQL: spritniveau (historik i sprit_tilstand) og video (sessions).

Forbindelse styres med miljøvariabler:
  PG_HOST (localhost), PG_PORT (5432), PG_USER (postgres), PG_PASS,
  PG_DB_INVENTORY (spritbeholdning), PG_DB_VIDEO (video)
Identifikation af enheden (skrives i hver række):
  BEHOLDER_ID (1), HOSPITAL ("Hospital"), LOKALE ("Lokale 1")
Grænse for "ved at løbe tør" i procent:
  LAV_GRAENSE (20)
"""
import os
from contextlib import closing

import psycopg2

PG = dict(
    host=os.getenv("PG_HOST", "localhost"),
    port=int(os.getenv("PG_PORT", "5432")),
    user=os.getenv("PG_USER", "sorent"),
    password=os.getenv("PG_PASS", "torskerogn"),
)
INV_DB = os.getenv("PG_DB_INVENTORY", "spritbeholdning")
VID_DB = os.getenv("PG_DB_VIDEO", "video")

BEHOLDER_ID = int(os.getenv("BEHOLDER_ID", "1"))
HOSPITAL = os.getenv("HOSPITAL", "Rigshospitalet, Biokemisk Afd.")
LOKALE = os.getenv("LOKALE", "Stue 42")
LAV_GRAENSE = int(os.getenv("LAV_GRAENSE", "20"))


def _conn(dbname):
    return psycopg2.connect(dbname=dbname, connect_timeout=5, **PG)


def init():
    """Opretter manglende tabeller og viewet sprit_status.
    sprit_tilstand bliver en historik: primærnøglen på beholder_id fjernes, så samme
    beholder kan have mange målinger."""
    with closing(_conn(INV_DB)) as c, c, c.cursor() as cur:
        cur.execute(f"""
        CREATE TABLE IF NOT EXISTS sprit_tilstand(
            beholder_id integer,
            hospital    text,
            lokale      text,
            indhold     integer,
            created_at  timestamp without time zone DEFAULT now());
        ALTER TABLE sprit_tilstand DROP CONSTRAINT IF EXISTS sprit_tilstand_pkey;
        CREATE INDEX IF NOT EXISTS sprit_tilstand_beholder_tid
            ON sprit_tilstand(beholder_id, created_at DESC);
        -- seneste måling pr. beholder; lav = ved at løbe tør
        CREATE OR REPLACE VIEW sprit_status AS
            SELECT DISTINCT ON (beholder_id)
                   beholder_id, hospital, lokale, indhold, created_at,
                   indhold <= {LAV_GRAENSE} AS lav
            FROM sprit_tilstand
            ORDER BY beholder_id, created_at DESC;
        """)
    with closing(_conn(VID_DB)) as c, c, c.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions(
            id          BIGSERIAL PRIMARY KEY,
            beholder_id integer,
            hospital    text,
            lokale      text,
            ts_start    timestamp without time zone DEFAULT now(),
            ts_end      timestamp without time zone,
            rub_seconds double precision,
            approved    boolean,
            file_path   text);
        -- en ældre sessions-tabel kan mangle disse kolonner
        ALTER TABLE sessions ADD COLUMN IF NOT EXISTS beholder_id integer;
        ALTER TABLE sessions ADD COLUMN IF NOT EXISTS hospital text;
        ALTER TABLE sessions ADD COLUMN IF NOT EXISTS lokale text;
        """)


# ---------- Spritniveau ----------
def log_level(indhold):
    """Gemmer en ny måling (historik). indhold = fyldning i procent (0-100)."""
    with closing(_conn(INV_DB)) as c, c, c.cursor() as cur:
        cur.execute("INSERT INTO sprit_tilstand(beholder_id, hospital, lokale, indhold, created_at) "
                    "VALUES (%s, %s, %s, %s, now())",
                    (BEHOLDER_ID, HOSPITAL, LOKALE, int(indhold)))


# ---------- Video ----------
def start_session(file_path):
    with closing(_conn(VID_DB)) as c, c, c.cursor() as cur:
        cur.execute("INSERT INTO sessions(beholder_id, hospital, lokale, ts_start, file_path) "
                    "VALUES (%s, %s, %s, now(), %s) RETURNING id",
                    (BEHOLDER_ID, HOSPITAL, LOKALE, file_path))
        return cur.fetchone()[0]


def end_session(session_id, rub_seconds, approved):
    with closing(_conn(VID_DB)) as c, c, c.cursor() as cur:
        cur.execute("UPDATE sessions SET ts_end = now(), rub_seconds = %s, approved = %s "
                    "WHERE id = %s", (rub_seconds, bool(approved), session_id))