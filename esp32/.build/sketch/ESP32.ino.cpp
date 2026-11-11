#include <Arduino.h>
#line 1 "C:\\KEA\\3 SEMESTER PROJEKT\\ESP32\\ESP32.ino"
// Minimal test: blink indbygget LED (GPIO2) + forbind til Wi-Fi + udskriv status.
#include <WiFi.h>

const char* WIFI_SSID = "HutSpot";
const char* WIFI_PASS = "torskerogn";

#line 7 "C:\\KEA\\3 SEMESTER PROJEKT\\ESP32\\ESP32.ino"
void setup();
#line 17 "C:\\KEA\\3 SEMESTER PROJEKT\\ESP32\\ESP32.ino"
void loop();
#line 7 "C:\\KEA\\3 SEMESTER PROJEKT\\ESP32\\ESP32.ino"
void setup() {
  Serial.begin(115200);
  pinMode(2, OUTPUT);
  delay(1000);
  Serial.println();
  Serial.println("ESP32 startet");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
}

void loop() {
  digitalWrite(2, !digitalRead(2));   // blink hvert sekund
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi OK, IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.print("Venter paa Wi-Fi, status=");
    Serial.println(WiFi.status());
  }
  delay(1000);
}

