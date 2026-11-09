import psycopg2
from psycopg2.extras import RealDictCursor

# Konfigurer adgangsdata til din lokalserver
DB_CONFIG = {
    "dbname": "video",
    "user": "sorent",
    "password": "0808",
    "host": "localhost",
    "port": "5432"
}

def gem_dispenser_haendelse(beholder_id: str, hospital: str, lokale: str, compliance: bool = None):
    """Indsætter en ny hændelse fra spritdispenseren i PostgreSQL-databasen."""
    sql = """
        INSERT INTO dispenser_telemetry (beholder_id, hospital, lokale, compliance_status)
        VALUES (%s, %s, %s, %s);
    """
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute(sql, (beholder_id, hospital, lokale, compliance))
        conn.commit()
        cur.close()
        conn.close()
        print(f"[DATABASE] Gemte hændelse: {lokale} for {beholder_id}")
    except Exception as e:
        print(f"[DATABASE FEJL] Kunne ikke gemme til PostgreSQL: {e}")