"""Raspberry Pi: MQTT-modtager, servo (sprit), kamera (godkend gnidning), logning."""
import json
import os
import ssl
import threading
import time
from datetime import datetime

import cv2
import numpy as np
import paho.mqtt.client as mqtt
from gpiozero import AngularServo
from gpiozero.pins.pigpio import PiGPIOFactory

import db

# ---------- Konfiguration (kan overstyres med miljøvariabler) ----------
BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "8883"))
CA_CERT = os.getenv("MQTT_CA", "/etc/mosquitto/certs/ca.crt")
MQTT_USER = os.getenv("MQTT_USER", "pi")
MQTT_PASS = os.getenv("MQTT_PASS", "")

SERVO_PIN = 18            # hardware-PWM
SERVO_REST = 0            # grader
SERVO_PRESS = 60          # grader - juster til din pumpe
PRESS_SECONDS = 0.4
ML_PER_PRESS = 1.5

RUB_REQUIRED_S = 10.0     # samlet tid med gnidning for godkendelse
SESSION_TIMEOUT_S = 30.0  # max varighed af en session
SKIN_MIN_FRAC = 0.04      # min. andel af billedet der skal være hud (hænder i billedet)
MOVE_MIN = 0.06           # min. andel af hudpixels, der ændrer sig mellem frames (bevægelse)
SKIN_LO = (0, 133, 77)    # YCrCb nedre grænse for hud
SKIN_HI = (255, 173, 127) # YCrCb øvre grænse for hud
CLIP_DIR = "clips"

os.makedirs(CLIP_DIR, exist_ok=True)
db.init()

servo = AngularServo(SERVO_PIN, min_angle=0, max_angle=180,
                     min_pulse_width=0.0005, max_pulse_width=0.0024,
                     initial_angle=SERVO_REST, pin_factory=PiGPIOFactory())

busy = threading.Lock()
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi-node")


def dispense():
    servo.angle = SERVO_PRESS
    time.sleep(PRESS_SECONDS)
    servo.angle = SERVO_REST
    time.sleep(0.2)
    return db.log_dispense(ML_PER_PRESS)  # (event_id, ml_left)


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
    """Én hel spritning: giv sprit, optag video og vurder gnidning."""
    if not busy.acquire(blocking=False):
        return
    try:
        event_id, left = dispense()
        path = os.path.join(CLIP_DIR, datetime.now().strftime("%Y%m%d_%H%M%S") + ".mp4")
        sid = db.start_session(event_id, path)
        client.publish("sprit/status", json.dumps({"ml_left": left}), qos=1)

        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 15, (640, 480))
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
            writer.write(cv2.resize(frame, (640, 480)))
            if rub_s >= RUB_REQUIRED_S:
                approved = True
                break

        cap.release()
        writer.release()
        db.end_session(sid, round(rub_s, 1), approved)
        client.publish("sprit/feedback",
                       json.dumps({"approved": approved, "rub_s": round(rub_s, 1)}), qos=1)
        print(f"Session {sid}: gnidning {rub_s:.1f}s, godkendt={approved}, tilbage={left:.0f} ml")
    finally:
        busy.release()


def on_connect(c, userdata, flags, rc, props=None):
    print("MQTT forbundet:", rc)
    c.subscribe([("sprit/hand", 1), ("sprit/telemetry", 0), ("sprit/refill", 1)])


def on_message(c, userdata, msg):
    try:
        data = json.loads(msg.payload or b"{}")
    except ValueError:
        return
    if msg.topic == "sprit/hand":
        threading.Thread(target=session, daemon=True).start()
    elif msg.topic == "sprit/telemetry" and "supply_v" in data:
        db.log_supply(float(data["supply_v"]))
    elif msg.topic == "sprit/refill":
        db.refill()


client.username_pw_set(MQTT_USER, MQTT_PASS)
client.tls_set(ca_certs=CA_CERT, tls_version=ssl.PROTOCOL_TLS_CLIENT)
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, keepalive=30)

try:
    client.loop_forever()
finally:
    servo.angle = SERVO_REST