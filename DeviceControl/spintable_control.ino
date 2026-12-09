// SpinTable Control

#include <AccelStepper.h>

////////////////////////////////////////////////////
// Config
////////////////////////////////////////////////////

// Steps
#define REV_STEPS 200 // Steps per revolution
#define MICRO_STEPS 32 // Microsteps per step

// Motor driver
#define DIR_PIN 2
#define STEP_PIN 3
#define MOTOR_INTERFACE_TYPE 1

AccelStepper stepper(MOTOR_INTERFACE_TYPE, STEP_PIN, DIR_PIN);

// Default values
int defaultMaxSpeed = 200; // steps/s
int defaultAcceleration = 100; // steps/s^2

// Target positions (degrees)
int targets[] = {0, 50, 125, 180, 230, 295};
int num_targets = 6;

String serial_input = "";

////////////////////////////////////////////////////
// Help Message
////////////////////////////////////////////////////

void print_help() {
  Serial.println("Commands:");
  Serial.println(" - Reprint this screen: . . . 'HELP'");
  Serial.println(" - Set home step: . . . . . . 'HOME'");
  Serial.println(" - Move to target:  . . . . . 'MOVE,[target_id]'");
  Serial.println(" - Move degrees:  . . . . . . 'DEG,[degrees]'");
  Serial.println(" - Move steps:  . . . . . . . 'STEP,[steps]'");
  Serial.println(" - Set max speed (RPM): . . . 'SPD,[rpm]'");
  Serial.println(" - Set max speed (steps/s): . 'SPD,[steps/s]'");
  Serial.println(" - Set acceleration:  . . . . 'ACC,[steps/s^2]'");
  Serial.println(" - Get current step:  . . . . 'POS'");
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
    Serial.print("Invalid target ID.");
  } else {
    Serial.print("Moving to target ");
    Serial.print(target_id);
    Serial.print(" at ");
    Serial.print(targets[target_id]);
    Serial.println(" degrees.");

    int steps = int((targets[target_id] / 360.0) * REV_STEPS);

    stepper.moveTo(steps * MICRO_STEPS);
  }
}

void deg_command(int degrees) {
  int steps = int((degrees / 360.0) * REV_STEPS);

  Serial.print("Moving ");
  Serial.print(degrees);
  Serial.print(" degrees (");
  Serial.print(steps);
  Serial.println(" steps).");

  stepper.move(steps * MICRO_STEPS);
}

void step_command(int steps) {
  Serial.print("Moving ");
  Serial.print(steps);
  Serial.println(" steps.");

  stepper.move(steps * MICRO_STEPS);
}

void rpm_command(int rpm) {
  int speed = int((rpm / 60.0) * REV_STEPS);

  Serial.print("Setting max speed to ");
  Serial.print(rpm);
  Serial.print(" RPM (");
  Serial.print(speed);
  Serial.println(" steps/s).");

  stepper.setMaxSpeed(speed * MICRO_STEPS);
}

void spd_command(int speed) {
  Serial.print("Setting max speed to ");
  Serial.print(speed);
  Serial.println(" steps/s.");

  stepper.setMaxSpeed(speed * MICRO_STEPS);
}

void acc_command(int acceleration) {
  Serial.print("Setting acceleration to ");
  Serial.print(acceleration);
  Serial.println(" steps/s^2.");

  stepper.setAcceleration(acceleration * MICRO_STEPS);
}

void pos_command() {
  Serial.print("Current position is ");
  Serial.print(stepper.currentPosition());
  Serial.println(".");
}