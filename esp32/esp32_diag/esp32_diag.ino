// Diagnose: viser Wi-Fi-styrke, hvorfor Wi-Fi falder af, og om Pi'ens MQTT-port kan nås.
// Ingen MQTT-bibliotek nødvendigt. Åbn Serial Monitor på 115200 baud.
#include <WiFi.h>

const char* WIFI_SSID = "HutSpot";
const char* WIFI_PASS = "torskerogn";
const char* MQTT_HOST = "10.178.40.5";   // Pi'ens IP
const int   MQTT_PORT = 1883;

void onWifiEvent(WiFiEvent_t event, WiFiEventInfo_t info) {
  if (event == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) {
    Serial.print("!! Wi-Fi mistet, aarsag (reason) = ");
    Serial.println(info.wifi_sta_disconnected.reason);
  } else if (event == ARDUINO_EVENT_WIFI_STA_GOT_IP) {
    Serial.print(">> Wi-Fi forbundet, IP: ");
    Serial.println(WiFi.localIP());
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\nDiagnose startet");
  Serial.print("Bygget: "); Serial.print(__DATE__); Serial.print(" "); Serial.println(__TIME__);
  Serial.print("MQTT_HOST i koden: "); Serial.println(MQTT_HOST);
  WiFi.onEvent(onWifiEvent);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
}

void loop() {
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi OK  signal (RSSI) = ");
    Serial.print(WiFi.RSSI());
    Serial.print(" dBm  IP = ");
    Serial.print(WiFi.localIP());
    Serial.print("  gateway = ");
    Serial.println(WiFi.gatewayIP());

    WiFiClient c;
    unsigned long t0 = millis();
    bool ok = c.connect(MQTT_HOST, MQTT_PORT, 4000);   // 4 s timeout
    Serial.print("TCP til ");
    Serial.print(MQTT_HOST); Serial.print(":"); Serial.print(MQTT_PORT);
    Serial.print(ok ? "  OK" : "  FEJL");
    Serial.print("  ("); Serial.print(millis() - t0); Serial.println(" ms)");
    c.stop();
  } else {
    Serial.println("Wi-Fi ikke forbundet...");
  }
  delay(3000);
}
