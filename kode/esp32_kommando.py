"""Sender en kommando til ESP32'en over MQTT (TLS). Brug: python3 esp32_kommando.py genstart
Login og CA hentes som i main.py (MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASS, MQTT_CA i .env).
Beskeden sendes IKKE som retained, så ESP32'en ikke genstarter igen ved hver opstart."""
import os
import ssl
import sys

import paho.mqtt.client as mqtt

import db  # indlæser .env (miljøvariabler)

KOMMANDOER = ("genstart",)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in KOMMANDOER:
        sys.exit(f"Brug: python3 esp32_kommando.py {'|'.join(KOMMANDOER)}")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi-kommando")
    pw = os.getenv("MQTT_PASS", "")
    if pw:
        client.username_pw_set(os.getenv("MQTT_USER", "pi"), pw)
    if os.getenv("MQTT_TLS", "0") == "1":
        client.tls_set(ca_certs=os.getenv("MQTT_CA", "/etc/mosquitto/certs/ca.crt"),
                       tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.connect(os.getenv("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883")), keepalive=10)
    client.loop_start()
    info = client.publish("sprit/kommando", sys.argv[1], qos=1, retain=False)
    info.wait_for_publish(timeout=5)
    client.loop_stop()
    client.disconnect()
    print(f"Sendt: {sys.argv[1]}")


if __name__ == "__main__":
    main()
