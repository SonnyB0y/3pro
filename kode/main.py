from video_db import gem_dispenser_haendelse

# Når sprit dispenseres og håndhygiejnen godkendes
gem_dispenser_haendelse(
    beholder_id="RPI_DISPENSER_01",
    hospital="hospital",
    lokale="lokale",
    compliance=True
)

"""
VÆSKE

import json
import paho.mqtt.client as mqtt
from database import gem_dispenser_haendelse

def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode())
        # Eksempel på modtaget JSON: {"device_id": "ESP32_TANK_01", "fluid_level_cm": 12.5}
        gem_dispenser_haendelse(
            device_id=data.get("device_id"),
            event_type="FLUID_LEVEL",
            fluid_level_cm=data.get("fluid_level_cm")
        )
    except Exception as e:
        print(f"Fejl ved behandling af MQTT-besked: {e}")

# Opsætning af MQTT Client
client = mqtt.Client()
client.on_message = on_message
client.connect("localhost", 1883, 60)
client.subscribe("spritdispenser/telemetri")
client.loop_start()

"""