

const int POT_PIN = A0;
const int LED_PIN = 13;
const int SEND_INTERVAL = 50;  // ms

unsigned long lastSendTime = 0;

void setup() {
  Serial.begin(9600);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
}

void loop() {
  // --- Receive commands from Python ---
  if (Serial.available() > 0) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd == "ON") {
      digitalWrite(LED_PIN, HIGH);
    } else if (cmd == "OFF") {
      digitalWrite(LED_PIN, LOW);
    }
  }

  // --- Send potentiometer value to Python ---
  unsigned long now = millis();
  if (now - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = now;
    int value = analogRead(POT_PIN);
    Serial.println(value);
  }
}
