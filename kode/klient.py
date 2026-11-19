"""Lille API-klient med requests: henter data fra dashboardets API med et bearer token.

Kør (API_KEY skal være sat, fx med:  set -a; . ./.env; set +a ):
    python3 klient.py
Miljøvariabler: API_URL (standard https://10.0.20.2:8000), API_KEY (tokenet),
API_CA (sti til ca.crt, så HTTPS-certifikatet fra vores egen CA kan verificeres).
"""
import os

import requests

URL = os.getenv("API_URL", "https://10.0.20.2:8000")
TOKEN = os.getenv("API_KEY", "")
CA = os.getenv("API_CA", "/etc/mosquitto/certs/ca.crt")


def hent(sti):
    """GET på API'et med  Authorization: Bearer <token>. Giver en fejl ved 401 eller anden fejlkode."""
    svar = requests.get(URL + sti, headers={"Authorization": f"Bearer {TOKEN}"}, verify=CA, timeout=5)
    svar.raise_for_status()
    return svar.json()


def main():
    print("Spritniveau:")
    for r in hent("/api/status"):
        print(f'  {r["hospital"]}, {r["lokale"]}: {r["indhold"]} %' + ("  (LAV)" if r["lav"] else ""))
    print("Gnidninger pr. dag (beholder 1):")
    for d in hent("/api/statistik/1"):
        print(f'  {d["dag"]}: {d["godkendte"]} af {d["antal"]} godkendt ({d["andel"]} %)')


if __name__ == "__main__":
    main()
