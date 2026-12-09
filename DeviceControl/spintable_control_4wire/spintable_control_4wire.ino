// SpinTable Control (4-wire H-bridge drivers: 2x DRV8871 or DRV8833)

#include <AccelStepper.h>

////////////////////////////////////////////////////
// Config
////////////////////////////////////////////////////

// Steps
#define REV_STEPS 200  // Full steps per revolution
#define MICRO_STEPS 2  // 1 = full step, 2 = half step (only options for H-bridge drivers)

// Motor driver pins: coil A (board 1 IN1, IN2), coil B (board 2 IN1, IN2)
#define IN1_PIN 6
#define IN2_PIN 9
#define IN3_PIN 10
#define IN4_PIN 11

// Step mode follows MICRO_STEPS, so distances always match
#if MICRO_STEPS == 1
  #define STEP_MODE AccelStepper::FULL4WIRE
#elif MICRO_STEPS == 2
  #define STEP_MODE AccelStepper::HALF4WIRE
#else
  #error "4-wire drivers support MICRO_STEPS 1 (full step) or 2 (half step) only"
#endif

AccelStepper stepper(STEP_MODE, IN1_PIN, IN2_PIN, IN3_PIN, IN4_PIN);

// Default values (in full steps; scaled by MICRO_STEPS below)
float defaultMaxSpeed = 200;     // full steps/s
float defaultAcceleration = 100; // full steps/s^2

// Target positions (degrees)
int targets[] = {0, 50, 125, 180, 230, 295};
int num_targets = 6;

String serial_input = "";

////////////////////////////////////////////////////
// Unit Conversion
////////////////////////////////////////////////////

// Degrees -> motor steps (in the current step mode), rounded to the nearest step
long deg_to_steps(float degrees) {
  return lround(degrees / 360.0 * REV_STEPS * MICRO_STEPS);
}

// Motor steps -> degrees
float steps_to_deg(long steps) {
  return steps * 360.0 / (REV_STEPS * MICRO_STEPS);
}

////////////////////////////////////////////////////
// Help Message
////////////////////////////////////////////////////

void print_help() {
  Serial.println("Commands:");
  Serial.println(" - Reprint this screen: . . . 'HELP'");
  Serial.println(" - Set home step: . . . . . . 'HOME'");
  Serial.println(" - Move to target:  . . . . . 'MOVE,[target_id]'");
  Serial.println(" - Move degrees:  . . . . . . 'DEG,[degrees]'");
  Serial.println(" - Move full steps: . . . . . 'STEP,[steps]'");
  Serial.println(" - Set max speed (RPM): . . . 'RPM,[rpm]'");
  Serial.println(" - Set max speed (steps/s): . 'SPD,[full steps/s]'");
  Serial.println(" - Set acceleration:  . . . . 'ACC,[full steps/s^2]'");
  Serial.println(" - Get current position:  . . 'POS'");
}

////////////////////////////////////////////////////
// Setup
////////////////////////////////////////////////////

void setup() {
  // Set default values
  stepper.setMaxSpeed(defaultMaxSpeed * MICRO_STEPS);
  stepper.setAcceleration(defaultAcceleration * MICRO_STEPS);
  stepper.setCurrentPosition(0);

  // Enable serial communication
  Serial.begin(115200);
  delay(80);

  Serial.println("= SpinTable Control Ready =");
  print_help();
}

////////////////////////////////////////////////////
// Main Control Loop
////////////////////////////////////////////////////

void loop() {
  handle_serial_input();

  stepper.run();
}

////////////////////////////////////////////////////
// Serial Parsing Functions
////////////////////////////////////////////////////

void handle_serial_input() {
  while (Serial.available()) {
    char inChar = (char)Serial.read();

    // Check for command termination
    if (inChar == '\n' || inChar == '\r') {
      serial_input.trim();

      if (serial_input.length() > 0) {
        Serial.print("Received: '");
        Serial.print(serial_input);
        Serial.println("'");

        // Parse command
        if (serial_input.equalsIgnoreCase("HELP")) {
          print_help();
        } else if (serial_input.equalsIgnoreCase("HOME")) {
          home_command();
        } else if (serial_input.startsWith("MOVE,")) {
          move_command(serial_input.substring(5).toInt());
        } else if (serial_input.startsWith("DEG,")) {
          deg_command(serial_input.substring(4).toInt());
        } else if (serial_input.startsWith("STEP,")) {
          step_command(serial_input.substring(5).toInt());
        } else if (serial_input.startsWith("RPM,")) {
          rpm_command(serial_input.substring(4).toInt());
        } else if (serial_input.startsWith("SPD,")) {
          spd_command(serial_input.substring(4).toInt());
        } else if (serial_input.startsWith("ACC,")) {
          acc_command(serial_input.substring(4).toInt());
        } else if (serial_input.equalsIgnoreCase("POS")) {
          pos_command();
        } else {
          Serial.println("Invalid command.");
          print_help();
        }
      }

      serial_input = "";
    } else {
      serial_input += inChar;
    }
  }
}

void home_command() {
  Serial.println("Setting home (zero) at current position.");

  stepper.setCurrentPosition(0);
}

void move_command(int target_id) {
  if (target_id < 0 || target_id >= num_targets) {
    Serial.println("Invalid target ID.");
  } else {
    long steps = deg_to_steps(targets[target_id]);

    Serial.print("Moving to target ");
    Serial.print(target_id);
    Serial.print(" at ");
    Serial.print(targets[target_id]);
    Serial.print(" degrees (step ");
    Serial.print(steps);
    Serial.println(").");

    stepper.moveTo(steps);
  }
}

void deg_command(int degrees) {
  long steps = deg_to_steps(degrees);

  Serial.print("Moving ");
  Serial.print(degrees);
  Serial.print(" degrees (");
  Serial.print(steps);
  Serial.println(" steps).");

  stepper.move(steps);
}

void step_command(int steps) {
  Serial.print("Moving ");
  Serial.print(steps);
  Serial.println(" full steps.");

  stepper.move((long)steps * MICRO_STEPS);
}

void rpm_command(int rpm) {
  float speed = rpm / 60.0 * REV_STEPS;

  Serial.print("Setting max speed to ");
  Serial.print(rpm);
  Serial.print(" RPM (");
  Serial.print(speed);
  Serial.println(" full steps/s).");

  stepper.setMaxSpeed(speed * MICRO_STEPS);
}

void spd_command(int speed) {
  Serial.print("Setting max speed to ");
  Serial.print(speed);
  Serial.println(" full steps/s.");

  stepper.setMaxSpeed((float)speed * MICRO_STEPS);
}

void acc_command(int acceleration) {
  Serial.print("Setting acceleration to ");
  Serial.print(acceleration);
  Serial.println(" full steps/s^2.");

  stepper.setAcceleration((float)acceleration * MICRO_STEPS);
}

void pos_command() {
  long pos = stepper.currentPosition();

  Serial.print("Current position is step ");
  Serial.print(pos);
  Serial.print(" (");
  Serial.print(steps_to_deg(pos));
  Serial.println(" degrees).");
}
