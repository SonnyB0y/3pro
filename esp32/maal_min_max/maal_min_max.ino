const int LEVEL_TRIG = 19;
const int LEVEL_ECHO = 21;

float readCm() {
  digitalWrite(LEVEL_TRIG, LOW);  delayMicroseconds(2);
  digitalWrite(LEVEL_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(LEVEL_TRIG, LOW);
  unsigned long d = pulseIn(LEVEL_ECHO, HIGH, 30000);
  return d == 0 ? -1.0 : d * 0.0343 / 2.0;
}

void setup() {
  Serial.begin(115200);
  pinMode(LEVEL_TRIG, OUTPUT);
  pinMode(LEVEL_ECHO, INPUT);
}

void loop() {
  Serial.print("Afstand: ");
  Serial.print(readCm(), 1);
  Serial.println(" cm");
  delay(500);
}