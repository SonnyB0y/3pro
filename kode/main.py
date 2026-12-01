"""Raspberry Pi: MQTT-modtager, pumpe (sprit), kamera (godkend gnidning), logning."""
import json
import os
import ssl
import threading
import time

import paho.mqtt.client as mqtt
from gpiozero import DistanceSensor, OutputDevice

import db
from config import CFG
from kamera import open_camera
from vision import is_rubbing

# ---------- Konfiguration (kan overstyres med miljøvariabler) ----------
BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
USE_TLS = os.getenv("MQTT_TLS", "0") == "1"   # sæt MQTT_TLS=1 og MQTT_PORT=8883 senere
CA_CERT = os.getenv("MQTT_CA", "/etc/mosquitto/certs/ca.crt")
MQTT_USER = os.getenv("MQTT_USER", "pi")
MQTT_PASS = os.getenv("MQTT_PASS", "")

PUMP_PIN = 17             # GPIO17 (pin 11) -> R1 220 ohm -> base på TIP41C, der tænder pumpen
PUMP_SECONDS = float(os.getenv("PUMP_SECONDS", CFG["pump_seconds"]))   # hvor længe pumpen kører pr. dosis (config.yaml)
PUMP_MAX_S = float(CFG["pump_max_s"])          # sikkerhed: pumpen må aldrig køre længere (ingen tørkørsel)

# Hånddetektion (HC-SR04 direkte på Pi'en)
HAND_TRIG_PIN = 23        # GPIO23 (pin 16)
HAND_ECHO_PIN = 24        # GPIO24 (pin 18) - via spændingsdeler 1k/2k!
HAND_CM = float(CFG["hand_cm"])            # hånd tættere end dette udløser
# HC-SR04 kan ikke måle under ca. 2 cm: sådan en måling er en fejl og ignoreres
HAND_MIN_CM = float(CFG["hand_min_cm"])
HAND_HITS = int(CFG["hand_hits"])             # på hinanden følgende målinger (ca. 0,3 s)
LOCKOUT_S = float(CFG["lockout_s"])           # pause efter en session er slut

RUB_REQUIRED_S = float(CFG["rub_required_s"])      # samlet tid med gnidning for godkendelse
SESSION_TIMEOUT_S = float(CFG["session_timeout_s"])  # max varighed af en session
WARMUP_S = float(CFG["kamera_opvarmning_s"])         # kameraet kasserer billeder, mens eksponeringen falder til ro

db.init()

try:  # pigpio giver stabil timing til ultralydssensoren; findes ikke på nyere Pi OS -> brug gpiozeros standard (lgpio)
    from gpiozero.pins.pigpio import PiGPIOFactory
    factory = PiGPIOFactory()
    print("GPIO: pigpio")
except Exception:
    factory = None
    print("GPIO: standard (lgpio)")
pump = OutputDevice(PUMP_PIN, active_high=True, initial_value=False, pin_factory=factory)  # starter slukket
hand_sensor = DistanceSensor(echo=HAND_ECHO_PIN, trigger=HAND_TRIG_PIN,
                             max_distance=1.0, queue_len=3, pin_factory=factory)

busy = threading.Lock()
last_end = 0.0            # tidspunkt hvor sidste session sluttede (pausen regnes herfra)
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi-node")


def dispense():
    """Kør pumpen i PUMP_SECONDS (max PUMP_MAX_S) og sluk den igen - også hvis noget går galt."""
    seconds = min(PUMP_SECONDS, PUMP_MAX_S)
    pump.on()
    try:
        time.sleep(seconds)
    finally:
        pump.off()


def session():
    """Én hel spritning: giv sprit og vurder gnidning live. Der gemmes ingen video eller billeder (GDPR)."""
    global last_end
    if not busy.acquire(blocking=False):
        return
    try:
        dispense()
        try:                                   # en databasefejl må ikke stoppe selve sessionen
            event_id = db.log_dispense()       # ét tryk = én række i dispenser_telemetry
            sid = db.start_session(event_id)
        except Exception as e:
            print("DB-fejl ved start af session:", e)
            sid = None
        client.publish("sprit/status", json.dumps({"dispensed": True}), qos=1)

        cap = open_camera()
        t_warm = time.time()
        # kassér billeder: eksponering og hvidbalance ændrer sig lige efter start
        while time.time() - t_warm < WARMUP_S:
            cap.read()
        rub_s, prev, approved = 0.0, None, False
        t_start = last = time.time()

        while time.time() - t_start < SESSION_TIMEOUT_S:
            ok, frame = cap.read()
            if not ok:
                break
            now = time.time()
            dt, last = now - last, now
            rubbing, prev = is_rubbing(frame, prev)
            if rubbing:
                rub_s += dt
            if rub_s >= RUB_REQUIRED_S:
                approved = True
                break

        cap.release()
        if sid is not None:
            try:
                db.end_session(sid, round(rub_s, 1), approved)
            except Exception as e:
                print("DB-fejl ved afslutning af session:", e)
        client.publish("sprit/feedback",
                       json.dumps({"approved": approved, "rub_s": round(rub_s, 1)}), qos=1)
        print(f"Session {sid}: gnidning {rub_s:.1f}s, godkendt={approved}")
    finally:
        last_end = time.time()          # pausen starter først, når sessionen er slut
        busy.release()


def hand_loop():
    """Poller ultralydssensoren; starter en session når en hånd er tæt på."""
    hits = 0
    while True:
        cm = hand_sensor.distance * 100
        hits = hits + 1 if HAND_MIN_CM <= cm < HAND_CM else 0
        if hits >= HAND_HITS and time.time() - last_end > LOCKOUT_S and not busy.locked():
            hits = 0
            print(f"Hånd registreret ({cm:.1f} cm)")
            threading.Thread(target=session, daemon=True).start()
        time.sleep(0.1)


def on_connect(c, userdata, flags, rc, props=None):
    print("MQTT forbundet:", rc)
    c.subscribe([("sprit/hand", 1), ("sprit/level", 0)])


def on_message(c, userdata, msg):
    try:
        data = json.loads(msg.payload or b"{}")
    except ValueError:
        return
    if msg.topic == "sprit/hand":
        threading.Thread(target=session, daemon=True).start()
    elif msg.topic == "sprit/level" and "pct" in data:
        if msg.retain:   # gemt besked fra brokeren (fx ved opstart): vis den, men log den ikke igen
            print(f"Niveau (gemt besked, ikke logget): {data}")
            return
        pct = db.parse_pct(data["pct"])
        if pct is None:
            print(f"Ugyldigt niveau ignoreret: {data}")
            return
        print(f"Niveau modtaget: {pct} %")
        db.log_level(pct)                          # historik i sprit_tilstand
        if pct <= db.LAV_GRAENSE:
            print(f"ADVARSEL: {db.HOSPITAL}, {db.LOKALE} (beholder {db.BEHOLDER_ID}) "
                  f"er ved at løbe tør: {pct} %")


if MQTT_PASS:
    client.username_pw_set(MQTT_USER, MQTT_PASS)
if USE_TLS:
    client.tls_set(ca_certs=CA_CERT, tls_version=ssl.PROTOCOL_TLS_CLIENT)
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, keepalive=30)

threading.Thread(target=hand_loop, daemon=True).start()

try:
    client.loop_forever()
finally:
    pump.off()
