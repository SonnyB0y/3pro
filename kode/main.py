"""Raspberry Pi: MQTT-modtager, servo (sprit), kamera (godkend gnidning), logning."""
import json
import os
import ssl
import threading
import time

import cv2
import numpy as np
import paho.mqtt.client as mqtt
from gpiozero import AngularServo, DistanceSensor

import db
from kamera import open_camera

# ---------- Konfiguration (kan overstyres med miljøvariabler) ----------
BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
USE_TLS = os.getenv("MQTT_TLS", "0") == "1"   # sæt MQTT_TLS=1 og MQTT_PORT=8883 senere
CA_CERT = os.getenv("MQTT_CA", "/etc/mosquitto/certs/ca.crt")
MQTT_USER = os.getenv("MQTT_USER", "pi")
MQTT_PASS = os.getenv("MQTT_PASS", "rdhyX418goPB3y8N4OhGDpo")

SERVO_PIN = 17            # hardware-PWM
SERVO_REST = 0            # grader
SERVO_PRESS = 60          # grader - juster til din pumpe
PRESS_SECONDS = 0.4

# Hånddetektion (HC-SR04 direkte på Pi'en)
HAND_TRIG_PIN = 23        # GPIO23 (pin 16)
HAND_ECHO_PIN = 24        # GPIO24 (pin 18) - via spændingsdeler 1k/2k!
HAND_CM = 15.0            # hånd tættere end dette udløser
HAND_HITS = 3             # på hinanden følgende målinger (ca. 0,3 s)
LOCKOUT_S = 5.0           # pause efter udløsning

RUB_REQUIRED_S = 5.0      # samlet tid med gnidning for godkendelse
SESSION_TIMEOUT_S = 30.0  # max varighed af en session
SKIN_MIN_FRAC = 0.04      # min. andel af billedet der skal være hud (hænder i billedet)
MOVE_MIN = 0.05           # kalibreret: stille <= 0,6 %, gnidning 7,7-60 %; min. andel af hudpixels, der ændrer sig mellem frames (bevægelse)
SKIN_LO = (0, 133, 77)    # YCrCb nedre grænse for hud
SKIN_HI = (255, 173, 127) # YCrCb øvre grænse for hud

db.init()

try:  # pigpio giver stabil servo-PWM; findes ikke på nyere Pi OS -> brug gpiozeros standard (lgpio)
    from gpiozero.pins.pigpio import PiGPIOFactory
    factory = PiGPIOFactory()
    print("GPIO: pigpio")
except Exception:
    factory = None
    print("GPIO: standard (lgpio)")
servo = AngularServo(SERVO_PIN, min_angle=0, max_angle=180,
                     min_pulse_width=0.0005, max_pulse_width=0.0024,
                     initial_angle=None, pin_factory=factory)  # None = ingen PWM, når den står stille
servo.angle = SERVO_REST      # kør til hvile ved opstart ...
time.sleep(0.5)
servo.detach()                # ... og slå signalet fra (mindre støj, ingen sitren)
hand_sensor = DistanceSensor(echo=HAND_ECHO_PIN, trigger=HAND_TRIG_PIN,
                             max_distance=1.0, queue_len=3, pin_factory=factory)

busy = threading.Lock()
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi-node")


def dispense():
    servo.angle = SERVO_PRESS
    time.sleep(PRESS_SECONDS)
    servo.angle = SERVO_REST
    time.sleep(0.5)
    servo.detach()            # stop PWM, så servoen ikke støjer eller sitrer


KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))


def is_rubbing(frame, prev_gray):
    """Ren OpenCV: hudfarve-segmentering + bevægelse inde i hudområdet.
    Gnidning = hænder (stort hudområde) i billedet, og hudområdet bevæger sig."""
    small = cv2.resize(frame, (320, 240))
    ycrcb = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2YCrCb)
    mask = cv2.inRange(ycrcb, SKIN_LO, SKIN_HI)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, KERNEL)

    # behold kun store sammenhængende områder (fjerner støj)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    clean = np.zeros_like(mask)
    for c in contours:
        if cv2.contourArea(c) > 800:
            cv2.drawContours(clean, [c], -1, 255, -1)

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    skin_px = cv2.countNonZero(clean)
    present = skin_px / clean.size > SKIN_MIN_FRAC
    moving = False
    if present and prev_gray is not None:
        diff = cv2.absdiff(gray, prev_gray)
        _, diff = cv2.threshold(diff, 15, 255, cv2.THRESH_BINARY)
        moving = cv2.countNonZero(cv2.bitwise_and(diff, clean)) / skin_px > MOVE_MIN
    return bool(present and moving), gray


def session():
    """Én hel spritning: giv sprit og vurder gnidning live. Der gemmes ingen video eller billeder (GDPR)."""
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
        busy.release()


def hand_loop():
    """Poller ultralydssensoren; starter en session når en hånd er tæt på."""
    hits, last = 0, 0.0
    while True:
        cm = hand_sensor.distance * 100
        hits = hits + 1 if cm < HAND_CM else 0
        if hits >= HAND_HITS and time.time() - last > LOCKOUT_S and not busy.locked():
            hits, last = 0, time.time()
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
        pct = round(float(data["pct"]))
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
    servo.angle = SERVO_REST