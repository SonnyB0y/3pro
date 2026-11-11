# Sprit-station (IoMT, 3. semester)

Håndhygiejnestation til hospitaler. En hånd ved dispenseren udløser en servo, der pumper sprit, og et kamera
vurderer, om hænderne gnides længe nok. Ved godkendelse vibrerer en motor, og en grøn diode blinker. Spritniveauet i
flasken måles hver time og vises på en hjemmeside, så personalet kan se, hvornår der skal fyldes på.

## Sådan hænger det sammen

```
 Hånd-sensor (HC-SR04) ─┐
 Pi Camera Module 3 ────┼─► Raspberry Pi 4 ──► servo (pumpe)
                        │   (main.py, MQTT, PostgreSQL, Flask)
 ESP32 ──── Wi-Fi ──────┘        ▲   │
  ├ niveausensor (HC-SR04)       │   └─► sprit/feedback ──► ESP32: vibrationsmotor + grøn LED
  └ sprit/level (hver time) ─────┘
```

1. Hånd-sensoren på Pi'en ser en hånd tættere end `HAND_CM`, og `main.py` starter en session.
2. Servoen trykker på pumpen, og trykket logges i databasen.
3. Kameraet analyserer billederne i hukommelsen (hudfarve og bevægelse). **Der gemmes hverken video eller billeder**
   (dataminimering, GDPR).
4. Hvis hænderne gnides i mindst `RUB_REQUIRED_S` sekunder, sender Pi'en `sprit/feedback` med `approved: true`, og
   ESP32'en vibrerer og tænder LED'en.
5. ESP32'en måler spritniveauet hver time og sender det til Pi'en, der gemmer det i PostgreSQL. Dashboardet viser det.

## Indhold

| Mappe/fil | Hvad |
|---|---|
| `main.py` | Pi: hånd-sensor, servo, kamera, MQTT, logning |
| `db.py` | Databaseforbindelse, tabeller og forespørgsler. Indlæser `.env` |
| `kamera.py` | Pi Camera (picamera2). Falder tilbage til USB-webcam |
| `kamera_test.py` | Kalibrering af gnidningsregistrering (gemmer `kalibrering.jpg`) |
| `servo_test.py`, `ultralyd_test/`, `led_vib_test/` | Små test af de enkelte dele |
| `ESP32/ESP32.ino` | ESP32: niveau-måling, MQTT, vibration og LED |
| `web/app.py`, `web/templates/bar.html` | Dashboard (Flask og Plotly) |
| `sikring/mqtt_sikring.sh` | Sikrer Mosquitto (TLS, login, ACL) |
| `backup/backup.sh`, `backup/backup.conf.example` | Natlig, krypteret backup |
| `seed_demo.py` | Demodata til dashboardet (kan slettes igen) |
| `.env.example` | Skabelon til indstillinger og kodeord |

## Hardware

**Enhed 1: Raspberry Pi 4** (Linux-server, 3,3 V logik)
| Del | Forbindelse |
|---|---|
| HC-SR04 (hånd) | VCC til Pin 2 (5 V), GND til Pin 6, TRIG til GPIO23 (Pin 16), ECHO til GPIO24 (Pin 18) via 1 kΩ/2 kΩ-deler |
| Servo MG90S | Signal til GPIO17 (Pin 11)\*, rød til Pin 4 (5 V), brun til Pin 14 (GND). 470 µF og 100 nF over rød/brun, tæt på servoen |
| Pi Camera Module 3 | CSI-porten (15-leder flexkabel) |

\* `SERVO_PIN` i `main.py` skal være 17. Standardværdien i koden er 18.

**Enhed 2: ESP32** (3,3 V logik, forsynes via USB)
| Del | Forbindelse |
|---|---|
| HC-SR04 (niveau) | VCC til VIN (5 V), GND, TRIG til GPIO19, ECHO til GPIO21 via 1 kΩ/2 kΩ-deler |
| Vibrationsmotor (Vybronics VC1234B016F) | 3,3 V til motor, derefter BC547C-kollektor. Emitter til GND. GPIO25 via 1 kΩ til basen. 1N4007 som friløbsdiode over motoren |
| Grøn LED | GPIO26 via 330 Ω, derefter GND |

HC-SR04's ECHO giver 5 V og må ikke gå direkte til en GPIO-pin. Spændingsdeleren bringer det ned til ca. 3,3 V.
Servo og vibrationsmotor må ikke drives direkte fra en GPIO-pin.

## MQTT

| Topic | Retning | Indhold |
|---|---|---|
| `sprit/level` | ESP32 til Pi | `{"cm":12.3,"pct":58}`. Sendes med retain. Logges i databasen |
| `sprit/feedback` | Pi til ESP32 | `{"approved":true,"rub_s":5.2}` |
| `sprit/status` | Pi til alle | `{"dispensed":true}` efter et tryk |
| `sprit/hand` | valgfri | Manuel test: starter en session |

Mosquitto kører krypteret på **port 8883 (TLS)** med brugernavn/kodeord og ACL på `sprit/*`.

## Databaser (PostgreSQL)

Tabellerne oprettes automatisk ved opstart (`db.init()`), men databaserne skal oprettes på forhånd.

- **`spritbeholdning`**: `sprit_tilstand` er historikken (beholder, hospital, lokale, indhold i %, tidspunkt). Viewet
  `sprit_status` viser seneste måling pr. beholder og markerer `lav`, når indholdet er under `LAV_GRAENSE` (20 %).
- **`video`**: `dispenser_telemetry` (ét tryk på pumpen pr. række) og `sessions` (hospital, lokale, start/slut, gnidetid,
  godkendt). Hver session peger på sit tryk via `dispense_event_id`. Navnet er historisk. Der gemmes ingen video.

## Opsætning

### 1. Pi (Raspberry Pi OS)
```bash
sudo apt install postgresql mosquitto mosquitto-clients python3-opencv python3-numpy \
     python3-picamera2 python3-gpiozero python3-psycopg2 python3-paho-mqtt python3-flask python3-plotly
```
Opret databaserne (`spritbeholdning` og `video`), og kopiér derefter indstillingerne:
```bash
cp .env.example .env     # ret kodeord og navne. .env må IKKE i git
python3 main.py          # starter Pi-delen
```
`.env` indlæses automatisk af `db.py`. Indstillingerne er `PG_USER`, `PG_PASS`, `PG_DB_INVENTORY`, `PG_DB_VIDEO`,
`HOSPITAL`, `LOKALE`, `BEHOLDER_ID`, `LAV_GRAENSE` og `MQTT_*` (se `.env.example`).

### 2. Sikre MQTT
```bash
sudo bash sikring/mqtt_sikring.sh <Pi-IP> <net, fx 10.178.40.0/24>
```
Scriptet laver certifikater, aktiverer TLS på port 8883, opretter brugere og ACL, og åbner porten i UFW.
Kodeordene vises én gang og gemmes i `/root/mqtt_kodeord.txt`. Sæt dem i `.env` (`MQTT_TLS=1`, `MQTT_PORT=8883`,
`MQTT_USER=pi`, `MQTT_PASS=...`).

### 3. ESP32
1. Arduino IDE med ESP32-pakken og biblioteket **PubSubClient**.
2. Åbn `ESP32/ESP32.ino`, og udfyld Wi-Fi, Pi'ens IP og MQTT-kodeord (kodeord skal ikke i git).
3. Til TLS: læg `ca_crt.h` (indeholder CA-certifikatet) i samme mappe, og sæt `#define USE_TLS 1`.
4. Kalibrér `LEVEL_EMPTY_CM` og `LEVEL_FULL_CM` til flasken. Upload.

### 4. Dashboard
```bash
cd web
API_KEY=hemmelig python3 app.py     # http://<Pi-IP>:8000
```
`API_KEY` kræves til JSON-endpoints (`/api/status`, `/api/historik/<id>`) i headeren `X-API-Key`.

### 5. Backup
Se `backup/backup.conf.example`. Kopiér til `backup.conf` (chmod 600), og sæt cron: `1 0 * * * /sti/backup.sh`.
Backuppen er krypteret med gpg og sendes med rsync over SSH til en maskine på et andet LAN.

## Justering og kalibrering

- Hånd: `HAND_CM`, `HAND_HITS`, `LOCKOUT_S` i `main.py`.
- Servo: `SERVO_PIN`, `SERVO_PRESS`, `PRESS_SECONDS`.
- Gnidning: `RUB_REQUIRED_S`, `SKIN_MIN_FRAC`, `MOVE_MIN`, `SKIN_LO`/`SKIN_HI`. Kør `python3 kamera_test.py` for at
  se tallene. Brug jævnt lys og neutral baggrund.
- Niveau: `LEVEL_EMPTY_CM`, `LEVEL_FULL_CM` i `ESP32.ino`.

## Sikkerhed og GDPR

- Ingen video og ingen billeder gemmes. Kameraet analyserer kun i hukommelsen.
- MQTT over TLS med login og ACL. API kræver nøgle. Pi'en kører UFW.
- Kodeord og nøgler ligger i `.env`, `backup.conf` og `.gpg_pass`, som ikke må i git.
- Backup er krypteret og ligger på en maskine i et andet LAN.

## Kendte begrænsninger

- MG90S-servoen er svag til den valgte pumpe. En kortere arm eller en kraftigere servo kan blive nødvendig.
- `pytest`-tests er endnu ikke skrevet.
- Gnidning vurderes med hudfarve og bevægelse (OpenCV) og kan påvirkes af lys og hudtone.
