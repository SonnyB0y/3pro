// Test af vibrationsmotor på ESP32 (GPIO25 -> 1 kohm -> BC547C)
// Serial Monitor: 115200 baud.
// Forløb (gentages hver 10. sekund):
//   1) 3 s fuld kraft (til måling med multimeter)
//   2) 1 s pause
//   3) 3 s halv kraft (PWM 50 %)
//   4) pause

const int MOTOR_PIN = 25;
const int PWM_FREQ = 1000;   // 1 kHz, som i det rigtige program
const int PWM_BITS = 8;      // 0..255

void motorPWM(int vaerdi) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(MOTOR_PIN, vaerdi);
#else
  ledcWrite(0, vaerdi);
#endif
}

void setup() {
  Serial.begin(115200);
  delay(500);
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(MOTOR_PIN, PWM_FREQ, PWM_BITS);
#else
  ledcSetup(0, PWM_FREQ, PWM_BITS);
  ledcAttachPin(MOTOR_PIN, 0);
#endif
  motorPWM(0);
  Serial.println("Motortest klar.");
}

void loop() {
  Serial.println("Fuld kraft i 3 s - mål nu");
  motorPWM(255);
  delay(3000);

  Serial.println("Stop");
  motorPWM(0);
  delay(1000);

  Serial.println("Halv kraft (PWM 50 %) i 3 s");
  motorPWM(128);
  delay(3000);

  Serial.println("Stop. Venter 10 s.");
  motorPWM(0);
  delay(3000);
  delay(7000);
}
