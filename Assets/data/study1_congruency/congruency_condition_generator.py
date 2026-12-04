import itertools
import random
import pandas as pd
import os

# -------------------------------
# Define the conditions
# -------------------------------
physical_size = [20, 40, 60, 80, 100, 120]
visual_size   = [50, 67.5, 75, 87.5, 100, 125, 150, 175, 200]

first_pid = 13
last_pid  = 20
repetitions = 5  # per condition

# Output base folder (p_sheets next to this script)
output_base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'p_sheets')
os.makedirs(output_base, exist_ok=True)

# -------------------------------
# Generate all physical × visual conditions
# -------------------------------
conditions = list(itertools.product(physical_size, visual_size))

# -------------------------------
# Generate trials for one participant
# -------------------------------
def generate_participant_trials(pid):
    trials = []

    # Repeat each condition
    repeated_conditions = conditions * repetitions

    # Counterbalance by shuffling order per participant
    random.shuffle(repeated_conditions)

    for trial_num, (phys, vis) in enumerate(repeated_conditions):
        trial = {
            'pid': pid,
            'trial': trial_num,
            'physicalSize': phys,
            'visualSize': vis,
            'congruent': None
        }
        trials.append(trial)

    return pd.DataFrame(trials)

# -------------------------------
# Save participant CSV
# -------------------------------
def save_participant_csv(pid, df, base_folder):
    participant_folder = os.path.join(base_folder, f'p{pid}')
    os.makedirs(participant_folder, exist_ok=True)

    csv_path = os.path.join(participant_folder, f'p{pid}_conditions.csv')
    df.to_csv(csv_path, index=False)
    print(f"Saved {csv_path}")

# -------------------------------
# Main loop
# -------------------------------
for pid in range(first_pid, last_pid + 1):
    df = generate_participant_trials(pid)
    save_participant_csv(pid, df, output_base)
