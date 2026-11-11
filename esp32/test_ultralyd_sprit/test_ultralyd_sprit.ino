// Test af ultralydssensor (HC-SR04 eller lignende). Ingen Wi-Fi/MQTT.
// TRIG = GPIO19, ECHO = GPIO21 (via spændingsdeler). Skriver afstand i Serial Monitor (115200 baud).

const int TRIG_PIN = 19;
const int ECHO_PIN = 21;

float readCm() {
  digitalWrite(TRIG_PIN, LOW);  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long d = pulseIn(ECHO_PIN, HIGH, 30000);   // timeout 30 ms
  return d == 0 ? -1.0 : d * 0.0343 / 2.0;
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);
  delay(1000);
  Serial.println("\nUltralyd-test startet");
}

void loop() {
  float cm = readCm();
  if (cm < 0) {
    Serial.println("Intet ekko (tjek VCC paa VIN, GND, TRIG/ECHO og spaendingsdeler)");
  } else {
    Serial.print("Afstand: ");
    Serial.print(cm, 1);
    Serial.println(" cm");
  }
  delay(300);
}
