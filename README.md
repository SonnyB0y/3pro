# Spritdispenser (IoMT, 3. semester)

Håndhygiejnestation til hospitaler (Rigshospitalet). Når en hånd nærmer sig dispenseren, pumper en pumpe sprit ud, og et
kamera vurderer, om hænderne gnides længe nok. Ved godkendelse vibrerer en motor, og en grøn LED blinker. Spritniveauet i
flasken måles hver time og vises på et dashboard, så personalet kan se, hvornår flasken skal skiftes.

## Sådan hænger det sammen

```
 Hånd-sensor (HC-SR04) ─┐
 Pi Camera Module 3 ────┼─► Raspberry Pi 4 ──► pumpe (via TIP41C)
                        │   (main.py, MQTT, PostgreSQL, Flask)
 ESP32 ──── Wi-Fi ──────┘        ▲   │
  ├ niveausensor (HC-SR04)       │   └─► sprit/feedback ──► ESP32: vibrationsmotor + grøn LED
  └ sprit/level (hver time) ─────┘
```

1. Hånd-sensoren på Pi'en ser en hånd tættere end `hand_cm`, og `main.py` starter en session.
2. Pumpen kører `pump_seconds` (højst `pump_max_s`), og doseringen logges i databasen.
3. Kameraet analyserer billederne i hukommelsen (hudfarve og bevægelse, `vision.py`). **Der gemmes hverken video eller
   billeder** (dataminimering, GDPR).
4. Hvis hænderne gnides i mindst `rub_required_s` sekunder, sender Pi'en `sprit/feedback` med `approved: true`, og
   ESP32'en vibrerer og tænder LED'en.
5. ESP32'en måler spritniveauet hver time og sender det til Pi'en, der validerer værdien (regex og område 0-100) og gemmer
   den i PostgreSQL. Dashboardet viser den.

## Mapper og filer

| Sti | Hvad |
|---|---|
| `kode/main.py` | Pi: hånd-sensor, pumpe, kamera, MQTT og logning |
| `kode/pi_main.py` | Udgave af Pi-programmet, hvor pausen regnes fra sessionens slutning |
| `kode/db.py` | Database, tabeller og forespørgsler. Indlæser `.env`. `parse_pct()` validerer niveaumålinger med regex |
| `kode/vision.py` | Gnidningsvurdering med OpenCV (`is_rubbing`), uafhængig af kameraet |
| `kode/kamera.py` | Pi Camera (picamera2), med USB-webcam som reserve |
| `kode/config.py`, `kode/config.yaml` | Indstillinger, der kan justeres uden at ændre koden |
| `kode/klient.py` | Lille API-klient (bearer token, HTTPS med egen CA) |
| `kode/esp32_kommando.py` | Sender en kommando (fx genstart) til ESP32'en over MQTT |
| `kode/mqtt_sikring.sh` | Sikrer Mosquitto (TLS, login, ACL) |
| `kode/web/app.py`, `kode/web/templates/bar.html` | Dashboard og API (Flask og Plotly) |
| `kode/kamera_diag.py`, `kode/pumpe_test.py` | Kalibrering af gnidning og måling af pumpen |
| `kode/tests/` | Automatiske tests (pytest) |
| `kode/.env_example` | Skabelon til indstillinger og kodeord |
| `esp32/sprit/sprit.ino` | ESP32: niveaumåling, MQTT, vibration og LED |
| `esp32/secrets.h.example` | Skabelon til Wi-Fi og MQTT-kodeord på ESP32'en |
| `esp32/motor_test`, `esp32_diag`, `maal_min_max`, `test_ultralyd_sprit` | Små test af de enkelte dele |
| `backup/backup.sh`, `backup/backup.conf.example` | Natlig, krypteret backup af databasen |
| `tegninger/` | Systemtegninger, blok- og kredsløbsdiagrammer, netværksplan, Gantt |
| `wireshark/` | Optagelse af OSPF-trafik |

## Hardware

**Enhed 1: Raspberry Pi 4** (Linux-server, 3,3V logik)

| Del | Forbindelse |
|---|---|
| HC-SR04 (hånd) | VCC til pin 2 (5V), GND til pin 6, TRIG til GPIO23 (pin 16), ECHO til GPIO24 (pin 18) via 1kΩ/2kΩ-deler |
| Pumpe (3-5V, 150-200mA) | Mellem 5V (pin 4) og kollektoren på TIP41C. Emitter til GND (pin 14) |
| TIP41C (kontakt) | GPIO17 (pin 11) via R1 220Ω til basen. R2 10kΩ mellem base og GND holder pumpen slukket under opstart |
| Friløbsdiode D3 (1N4007) | Over pumpen, med stregen mod 5V |
| Afkobling | C1 470µF og C2 100nF over pumpens forsyning, tæt på pumpen |
| Pi Camera Module 3 | CSI-porten (15-leder flexkabel) |

**Enhed 2: ESP32** (3,3V logik, forsynes via USB)

| Del | Forbindelse |
|---|---|
| HC-SR04 (niveau) | VCC til VIN (5V), GND, TRIG til GPIO19, ECHO til GPIO21 via 1kΩ/2kΩ-deler |
| Vibrationsmotor (Vybronics VC1234B016F) | 3,3V til motoren, derefter kollektoren på BC547C. Emitter til GND. GPIO25 via R3 1kΩ til basen. 1N4007 som friløbsdiode over motoren. PWM styrer styrken |
| Grøn LED | GPIO26 via 330Ω, derefter GND |

HC-SR04's ECHO giver 5V og må ikke gå direkte til en GPIO-pin. Spændingsdeleren bringer det ned til ca. 3,3V. Pumpe og
vibrationsmotor må ikke drives direkte fra en GPIO-pin.

## MQTT

| Topic | Retning | Indhold |
|---|---|---|
| `sprit/level` | ESP32 til Pi | `{"cm":12.3,"pct":58}`. Sendes med retain. Gemmes i databasen, hvis `pct` er gyldig (0-100) |
| `sprit/feedback` | Pi til ESP32 | `{"approved":true,"rub_s":5.2}` |
| `sprit/status` | Pi til alle | `{"dispensed":true}` efter en dosering |
| `sprit/hand` | valgfri | Manuel test: starter en session |

Mosquitto kører krypteret på **port 8883 (TLS)** med brugernavn/kodeord og ACL på `sprit/*`.

## Databaser (PostgreSQL)

Tabellerne oprettes automatisk ved opstart (`db.init()`), men databaserne skal oprettes på forhånd.

- **`spritbeholdning`**: `sprit_tilstand` er historikken (beholder, hospital, lokale, indhold i %, tidspunkt). Viewet
  `sprit_status` viser seneste måling pr. beholder og markerer `lav`, når indholdet er under `lav_graense`.
- **`video`**: `dispenser_telemetry` (én dosering pr. række) og `sessions` (hospital, lokale, start/slut, gnidetid,
  godkendt). Hver session peger på sin dosering via `dispense_event_id`. Navnet er historisk. Der gemmes ingen video.

## Opsætning

### 1. Pi (Raspberry Pi OS)

```bash
sudo apt install postgresql mosquitto mosquitto-clients python3-opencv python3-numpy \
     python3-picamera2 python3-gpiozero python3-psycopg2 python3-paho-mqtt python3-flask python3-plotly \
     python3-yaml python3-requests
```

Opret databaserne (`spritbeholdning` og `video`), og kopiér derefter indstillingerne:

```bash
cd kode
cp .env_example .env     # ret navne og kodeord. .env må IKKE i git
python3 main.py          # starter Pi-delen
```

`.env` indlæses automatisk af `db.py`. Indstillingerne er `PG_USER`, `PG_PASS`, `PG_DB_INVENTORY`, `PG_DB_VIDEO`,
`HOSPITAL`, `LOKALE`, `BEHOLDER_ID`, `LAV_GRAENSE`, `MQTT_*`, `WEB_CERT`, `WEB_KEY` og `API_KEY` (se `.env_example`).

### 2. Sikre MQTT

```bash
sudo bash kode/mqtt_sikring.sh <Pi-IP> <net, fx 10.0.10.0/28>
```

Scriptet laver certifikater, aktiverer TLS på port 8883, opretter brugere og ACL og åbner porten i UFW. Kodeordene vises
én gang og gemmes i `/root/mqtt_kodeord.txt`. Sæt dem i `.env` (`MQTT_TLS=1`, `MQTT_PORT=8883`, `MQTT_USER=pi`,
`MQTT_PASS=...`).

### 3. ESP32

1. Arduino IDE med ESP32-pakken og biblioteket **PubSubClient**.
2. Kopiér `esp32/secrets.h.example` til `esp32/secrets.h`, og udfyld Wi-Fi, Pi'ens IP og MQTT-kodeord. `secrets.h` er
   ignoreret af git.
3. Til TLS: `ca_crt.h` (indeholder CA-certifikatet) skal ligge sammen med skitsen.
4. Kalibrér niveauet (`maal_min_max`), så tom og fuld flaske passer. Åbn `esp32/sprit/sprit.ino`, og upload.

### 4. Dashboard og API

```bash
cd kode/web
API_KEY=<nøgle> WEB_CERT=<sti til web.crt> WEB_KEY=<sti til web.key> python3 app.py   # https://<Pi-IP>:8000
```

Uden `WEB_CERT` og `WEB_KEY` kører dashboardet på HTTP (kun til test). API'et kræver headeren
`Authorization: Bearer <API_KEY>`:

| Adresse | Svar |
|---|---|
| `/api/status` | Seneste niveau pr. beholder |
| `/api/historik/<id>` | Historik for en beholder |
| `/api/statistik/<id>` | Gnidninger pr. dag |
| `/api/travle-dage/<id>?min=5` | Dage med mindst `min` gnidninger |

`kode/klient.py` er et eksempel på en klient, der bruger API'et over HTTPS.

### 5. Backup

Se `backup/backup.conf.example`. Kopiér til `backup.conf` (`chmod 600`), og sæt cron: `1 0 * * * /sti/backup.sh`.
Backuppen er krypteret med gpg og sendes med rsync over SSH til en server på et andet LAN.

## Indstillinger og kalibrering

Indstillingerne ligger i `kode/config.yaml`. En miljøvariabel med samme navn i store bogstaver (fx `PUMP_SECONDS`)
vinder over filen.

| Indstilling | Betydning |
|---|---|
| `hand_cm`, `hand_min_cm`, `hand_hits` | Afstand, der udløser en dosering, mindste målbare afstand og antal målinger i træk |
| `lockout_s` | Pause efter en dosering |
| `pump_seconds`, `pump_max_s` | Pumpetid pr. dosis og sikkerhedsgrænse (pumpen slukkes altid) |
| `rub_required_s`, `session_timeout_s` | Gnidetid for godkendelse og længste session |
| `kamera_opvarmning_s` | Billeder, der kasseres, mens kameraet finder eksponering |
| `lav_graense` | Niveau (%), hvor beholderen markeres som lav |

Gnidning: `SKIN_MIN_FRAC`, `MOVE_MIN`, `SKIN_LO` og `SKIN_HI` i `vision.py`. Kør `python3 kamera_diag.py` for at se
tallene, og brug jævnt lys og neutral baggrund.

## Tests

```bash
cd kode
python3 -m pytest
```

Testene dækker API'et, konfigurationen, databasefunktionerne (inkl. regex-validering), API-klienten og
gnidningsvurderingen. Database, nøgler og netværk erstattes med falske udgaver, så testene kører uden PostgreSQL og uden
Pi. Pumpe, sensorer, kamera og ESP32 er testet manuelt.

## Sikkerhed og GDPR

- Ingen video og ingen billeder gemmes. Kameraet analyserer kun i hukommelsen.
- MQTT over TLS med login og ACL. Dashboard og API bruger HTTPS. API'et kræver bearer token.
- Input valideres (regex på niveau, `<int:...>` på API-adresser, parametriseret SQL).
- Pi'en kører UFW, SSH med nøgle og fail2ban.
- Kodeord og nøgler ligger i `.env`, `secrets.h`, `backup.conf` og `.gpg_pass`, som ikke må i git.
- Backup er krypteret og ligger på en server i et andet LAN. Logs sendes til samme server.

## Kendte begrænsninger

- Doseringen er open loop: pumpen kører i en fast tid, og mængden måles ikke.
- Gnidning vurderes med hudfarve og bevægelse (OpenCV) og kan påvirkes af lys og hudtone.
- Alle ESP32'er sender på samme topic, så Pi'en kan ikke skelne mellem flere flasker.
- Flasks indbyggede webserver er til få brugere. Ved mange brugere skal den skiftes ud.
- Håndtråden i `main.py` overvåges ikke og kan stoppe uden besked.
