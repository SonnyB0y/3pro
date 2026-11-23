// ESP32-node:
//  - måler spritniveau med ultralyd og sender det til Pi'en over MQTT hver time
//  - vibrerer og blinker en grøn LED 3 gange i takt, når Pi'en melder godkendt gnidning af hænder
// MQTT over TLS (port 8883) med brugernavn og kodeord. Bibliotek: PubSubClient (Nick O'Leary)
// Kræver filen ca_crt.h (laves af mqtt_sikring.sh på Pi'en) i samme mappe som denne fil.
// USE_TLS = 1: krypteret MQTT (port 8883, login). Kræver ca_crt.h.
// USE_TLS = 0: åben MQTT (port 1883, ingen login). Kun til test, før mqtt_sikring.sh har kørt.
#define USE_TLS 1   // sæt til 1, når ca_crt.h ligger i mappen og Pi-brokeren er sikret

#include <WiFi.h>
#include <PubSubClient.h>
#include <time.h>
#include "secrets.h"
#if USE_TLS
  #include <WiFiClientSecure.h>
  #include "ca_crt.h"
#endif

// ---------- Netværk ----------
const char* MQTT_HOST = "10.0.20.2";   // Pi'ens IP
#if USE_TLS
  const int MQTT_PORT = 8883;
#else
  const int MQTT_PORT = 1883;
#endif
const char* MQTT_USER = "esp32";

// ---------- Pins ----------
const int LEVEL_TRIG = 19;   // ultralyd TRIG
const int LEVEL_ECHO = 21;   // ultralyd ECHO via spændingsdeler 1k/2k (5 V -> 3,3 V)
const int VIB_PIN = 25;      // vibrationsmotor via NPN-transistor (1k basismodstand) + frihjulsdiode
const int LED_PIN = 26;      // grøn LED + 330 ohm

// ---------- Parametre ----------
const unsigned long LEVEL_INTERVAL_MS = 3600000UL;  // hver time
const unsigned long SERIAL_BAUD = 115200;           // sæt Serial Monitor til samme hastighed
const int LEVEL_TRIES = 10;                         // max antal forsøg på at måle niveauet
const int PULSES = 3;                               // antal impulser (LED-blink og vibrationer sammen)
const unsigned long PULSE_ON_MS = 450;              // tændt pr. impuls (længere = kraftigere vibration)
const unsigned long PULSE_OFF_MS = 250;             // pause mellem impulser
// Afstand sensor -> væske. Mål selv med tom og fuld flaske.
const float LEVEL_EMPTY_CM = 20.2;   // målt med tom flaske
const float LEVEL_FULL_CM = 3.6;    // målt med fuld flaske

#if USE_TLS
  WiFiClientSecure net;
#else
  WiFiClient net;
#endif
PubSubClient mqtt(net);
unsigned long lastLevel = 0;
bool firstLevelSent = false;
unsigned long pulseNextAt = 0;
int pulseToggles = 0;     // resterende skift (tændt/slukket) i sekvensen
bool pulseState = false;

float readCm() {
  digitalWrite(LEVEL_TRIG, LOW);  delayMicroseconds(2);
  digitalWrite(LEVEL_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(LEVEL_TRIG, LOW);
  unsigned long d = pulseIn(LEVEL_ECHO, HIGH, 30000);
  return d == 0 ? -1.0 : d * 0.0343 / 2.0;
}

// Median af n målinger; ignorerer timeouts. -1 hvis ingen gyldige.
float medianCm(int n) {
  float v[9]; int k = 0;
  for (int i = 0; i < n && k < 9; i++) {
    float c = readCm();
    if (c > 2.0 && c < 400.0) v[k++] = c;
    delay(60);
  }
  if (k == 0) return -1.0;
  for (int i = 0; i < k - 1; i++)
    for (int j = i + 1; j < k; j++)
      if (v[j] < v[i]) { float t = v[i]; v[i] = v[j]; v[j] = t; }
  return v[k / 2];
}

void sendLevel() {
  float cm = -1.0;
  for (int i = 1; i <= LEVEL_TRIES && cm < 0; i++) {   // prøv til der kommer et svar, max LEVEL_TRIES gange
    cm = medianCm(7);
    if (cm < 0) {
      Serial.print("Maaling "); Serial.print(i); Serial.print("/"); Serial.print(LEVEL_TRIES);
      Serial.println(" gav intet svar");
      delay(300);
    }
  }
  if (cm < 0) {
    Serial.println("Niveau: ingen gyldig maaling efter alle forsoeg (tjek sensor/kobling)");
    return;                                            // ingen signaler ved fejl
  }
  float pct = (LEVEL_EMPTY_CM - cm) / (LEVEL_EMPTY_CM - LEVEL_FULL_CM) * 100.0;
  pct = constrain(pct, 0.0, 100.0);
  char buf[56];
  snprintf(buf, sizeof(buf), "{\"cm\":%.1f,\"pct\":%.0f}", cm, pct);
  mqtt.publish("sprit/level", buf, true);   // retained: seneste værdi findes altid
  Serial.print("Niveau sendt: "); Serial.println(buf);
}

// Pi'en melder godkendt gnidning -> vibrér og blink LED 3 gange i takt (uden delay, så MQTT ikke blokeres)
void onMessage(char* topic, byte* payload, unsigned int len) {
  String s; for (unsigned int i = 0; i < len; i++) s += (char)payload[i];
  s.replace(" ", "");
  Serial.print("Modtaget "); Serial.print(topic); Serial.print(": "); Serial.println(s);
    if (String(topic) == "sprit/kommando") {
    if (millis() < 10000) return;   // ignorer gemte beskeder lige efter opstart, ellers kan den genstarte i løkke
    if (s == "genstart") { Serial.println("Genstarter..."); delay(200); ESP.restart(); }
    return;
  }
  if (String(topic) == "sprit/feedback" && s.indexOf("\"approved\":true") >= 0) {
    unsigned long now = millis();
    pulseState = true;                                     // første impuls starter nu
    digitalWrite(VIB_PIN, HIGH); digitalWrite(LED_PIN, HIGH);
    pulseToggles = PULSES * 2 - 1; pulseNextAt = now + PULSE_ON_MS;
  }
}

void connectWifi() {
  Serial.print("Wi-Fi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.print(" OK, IP: "); Serial.println(WiFi.localIP());
  Serial.print("Signalstyrke (RSSI): "); Serial.print(WiFi.RSSI()); Serial.println(" dBm");
}

// TLS tjekker, at certifikatet er gyldigt lige nu, så uret skal være rigtigt (NTP)
void syncTime() {
  Serial.print("Tid (NTP)");
  configTime(3600, 3600, "pool.ntp.org", "time.google.com");
  unsigned long t0 = millis();
  while (time(nullptr) < 1700000000 && millis() - t0 < 20000) { delay(500); Serial.print("."); }
  Serial.println(time(nullptr) < 1700000000 ? " FEJL: ingen tid, TLS vil fejle" : " OK");
}

void connectMqtt() {
  while (!mqtt.connected()) {
    Serial.print(USE_TLS ? "MQTT (TLS)... " : "MQTT (ÅBEN, test)... ");
#if USE_TLS
    bool ok = mqtt.connect("esp32-node", MQTT_USER, MQTT_PASS);
#else
    bool ok = mqtt.connect("esp32-node");
#endif
    if (ok) {
      Serial.println("OK");
      mqtt.subscribe("sprit/feedback");
            mqtt.subscribe("sprit/kommando");
    } else {
      Serial.print("fejl rc="); Serial.print(mqtt.state());   // 5 = forkert bruger/kodeord eller ACL
#if USE_TLS
      char tlsErr[100] = "";
      net.lastError(tlsErr, sizeof(tlsErr));
      Serial.print("  TLS: "); Serial.print(tlsErr);
#endif
      Serial.println();
      delay(2000);
    }
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  pinMode(LEVEL_TRIG, OUTPUT); pinMode(LEVEL_ECHO, INPUT);
  pinMode(VIB_PIN, OUTPUT);    pinMode(LED_PIN, OUTPUT);
  digitalWrite(VIB_PIN, LOW);  digitalWrite(LED_PIN, LOW);
  delay(500);
  Serial.println("\nESP32-node startet");
  connectWifi();
#if USE_TLS
  syncTime();
  net.setCACert(CA_CERT);
#endif
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMessage);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWifi();
  if (!mqtt.connected()) connectMqtt();
  mqtt.loop();
  unsigned long now = millis();

  if (pulseToggles > 0 && now >= pulseNextAt) {          // vibration og LED pulserer sammen, uden delay
    pulseState = !pulseState;
    digitalWrite(VIB_PIN, pulseState ? HIGH : LOW);
    digitalWrite(LED_PIN, pulseState ? HIGH : LOW);
    pulseToggles--;
    pulseNextAt = now + (pulseState ? PULSE_ON_MS : PULSE_OFF_MS);
  }

  // Niveau: straks ved opstart, derefter hver time
  if (!firstLevelSent || now - lastLevel >= LEVEL_INTERVAL_MS) {
    firstLevelSent = true;
    lastLevel = now;
    sendLevel();
  }
  delay(20);
}
