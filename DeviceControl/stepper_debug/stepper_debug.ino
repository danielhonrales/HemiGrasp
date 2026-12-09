// Stepper Debug: DRV8833 + NEMA 17
// Drives the coils by hand (no library) so each part can be tested on its own.
// Open the Serial Monitor at 115200 baud, line ending "Newline", and send one command at a time.

#define IN1 6   // -> DRV8833 IN1 (coil A)
#define IN2 9   // -> DRV8833 IN2 (coil A)
#define IN3 10  // -> DRV8833 IN3 (coil B)
#define IN4 11  // -> DRV8833 IN4 (coil B)

// Full-step sequence (both coils on), same as AccelStepper FULL4WIRE
const uint8_t FULL_SEQ[4][4] = {
  {1, 0, 1, 0},
  {0, 1, 1, 0},
  {0, 1, 0, 1},
  {1, 0, 0, 1},
};

// Wave sequence (one coil on at a time): half the current, less torque
const uint8_t WAVE_SEQ[4][4] = {
  {1, 0, 0, 0},
  {0, 0, 1, 0},
  {0, 1, 0, 0},
  {0, 0, 0, 1},
};

int phase = 0;
bool waveMode = false;

void setPins(uint8_t a, uint8_t b, uint8_t c, uint8_t d) {
  digitalWrite(IN1, a);
  digitalWrite(IN2, b);
  digitalWrite(IN3, c);
  digitalWrite(IN4, d);
}

void applyPhase() {
  const uint8_t* p = waveMode ? WAVE_SEQ[phase] : FULL_SEQ[phase];
  setPins(p[0], p[1], p[2], p[3]);
}

void coilsOff() {
  setPins(0, 0, 0, 0);
}

void waitMicros(unsigned long us) {
  if (us >= 16000) delay(us / 1000);
  else delayMicroseconds(us);
}

// Step n times in direction dir (+1/-1) at stepsPerSec.
// With ramp, speed rises linearly from a slow start over the first quarter
// of the move and falls back over the last quarter, so the load can stop.
void runSteps(int n, int dir, float stepsPerSec, bool verbose, bool ramp) {
  const float startSps = min(10.0f, stepsPerSec);
  const int rampSteps = max(1, n / 4);
  for (int i = 0; i < n; i++) {
    float sps = stepsPerSec;
    if (ramp) {
      int fromEdge = min(i + 1, n - i);  // steps from the nearer end of the move
      float k = min(1.0f, (float)fromEdge / rampSteps);
      sps = startSps + (stepsPerSec - startSps) * k;
    }
    unsigned long interval = (unsigned long)(1000000.0 / sps);
    phase = (phase + dir + 4) % 4;
    applyPhase();
    if (verbose) {
      Serial.print("  step ");
      Serial.print(i + 1);
      Serial.print("/");
      Serial.print(n);
      Serial.print("  phase ");
      Serial.println(phase);
    }
    waitMicros(interval);
  }
}

void printHelp() {
  Serial.println(F("Commands:"));
  Serial.println(F("  a  - Coil A only (hold): shaft should lock firmly"));
  Serial.println(F("  b  - Coil B only (hold): shaft should lock firmly"));
  Serial.println(F("  A/B - Coil A/B reversed (uses IN2/IN4): should also lock firmly"));
  Serial.println(F("  0  - All coils off"));
  Serial.println(F("  s  - 8 slow steps forward (2 steps/s)"));
  Serial.println(F("  r  - 8 slow steps reverse (2 steps/s)"));
  Serial.println(F("  n/p - Single step forward/back and HOLD (check each phase by hand)"));
  Serial.println(F("  1-6 - One revolution at 25/50/100/200/400/800 steps/s (ramped, holds at end)"));
  Serial.println(F("  w  - Toggle wave mode (one coil at a time, half current)"));
  Serial.println(F("  h  - This help"));
}

void setup() {
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);
  coilsOff();

  Serial.begin(115200);
  delay(80);
  // If this banner shows up again without a reset, the Nano browned out (power problem).
  Serial.println(F("=== Stepper Debug Ready (boot) ==="));
  printHelp();
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == '\n' || c == '\r' || c == ' ') return;

  const float speeds[] = {25, 50, 100, 200, 400, 800};

  switch (c) {
    case 'a':
      Serial.println(F("Coil A on (IN1=H, IN2=L). Try turning the shaft by hand."));
      setPins(1, 0, 0, 0);
      break;
    case 'b':
      Serial.println(F("Coil B on (IN3=H, IN4=L). Try turning the shaft by hand."));
      setPins(0, 0, 1, 0);
      break;
    case 'A':
      Serial.println(F("Coil A REVERSED (IN1=L, IN2=H). Tests the IN2 wire."));
      setPins(0, 1, 0, 0);
      break;
    case 'B':
      Serial.println(F("Coil B REVERSED (IN3=L, IN4=H). Tests the IN4 wire."));
      setPins(0, 0, 0, 1);
      break;
    case '0':
      Serial.println(F("Coils off."));
      coilsOff();
      break;
    case 's':
      Serial.println(F("8 slow steps FORWARD. Each should be one clean 1.8 deg tick in the same direction."));
      runSteps(8, +1, 2, true, false);
      Serial.println(F("Done (holding)."));
      break;
    case 'r':
      Serial.println(F("8 slow steps REVERSE."));
      runSteps(8, -1, 2, true, false);
      Serial.println(F("Done (holding)."));
      break;
    case 'n':
    case 'p':
      phase = (phase + (c == 'n' ? 1 : -1) + 4) % 4;
      applyPhase();
      Serial.print(F("Holding phase "));
      Serial.print(phase);
      Serial.print(F("  pins IN1-4 = "));
      {
        const uint8_t* q = waveMode ? WAVE_SEQ[phase] : FULL_SEQ[phase];
        for (int i = 0; i < 4; i++) Serial.print(q[i]);
      }
      Serial.println(F("  -> shaft should be LOCKED, and 1.8 deg further than last phase"));
      break;
    case 'w':
      waveMode = !waveMode;
      Serial.print(F("Wave mode: "));
      Serial.println(waveMode ? F("ON (one coil at a time)") : F("OFF (both coils)"));
      break;
    case 'h':
      printHelp();
      break;
    default:
      if (c >= '1' && c <= '6') {
        float sps = speeds[c - '1'];
        Serial.print(F("One revolution (200 steps) at "));
        Serial.print(sps);
        Serial.println(F(" steps/s..."));
        runSteps(200, +1, sps, false, true);
        Serial.println(F("Done (holding; send 0 to release). Did it end where it started?"));
      } else {
        Serial.print(F("Unknown command: "));
        Serial.println(c);
      }
      break;
  }
}
