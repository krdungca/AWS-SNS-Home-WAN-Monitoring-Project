import subprocess

import time



# Targets

PLDT_FIBER_TARGET = "8.8.8.8"

SMARTBRO_5G_TARGET = "1.1.1.1"



# Expected paths

EXPECTED_PATHS = {

    "PLDT_FIBER": ["_gateway", "192.168.0.1", "192.168.1.1"],

    "SmartBro_5G": ["_gateway", "192.168.0.1", "smartbrosettings.net"]

}



# --- Logging disabled for now ---

# from pathlib import Path

# LOG_FILE = Path.home() / "wan_health_mtr.log"

# def log_line(message):

#     timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

#     with open(LOG_FILE, "a") as f:

#         f.write(f"{timestamp} | {message}\n")

#     print(f"{timestamp} | {message}")



def run_mtr(target):

    """Run MTR once and return list of hops."""

    try:

        result = subprocess.run(

            ["mtr", "-r", "-c", "1", target],

            capture_output=True,

            text=True,

            check=True

        )

        hops = []

        for line in result.stdout.splitlines():

            parts = line.strip().split()

            if len(parts) >= 2 and parts[1] != "???":

                hops.append(parts[1])

        return hops

    except Exception as e:

        print(f"Error running mtr to {target}: {e}")

        return []



def check_path(name, target):

    """Check if the observed path matches the expected path."""

    expected = EXPECTED_PATHS[name]

    hops = run_mtr(target)



    print(f"{name} observed hops: {hops}")



    if all(hop in hops for hop in expected):

        print(f"{name} path VALID (matches expected sequence).")

    else:

        print(f"[TEST MODE] Would send SNS alert: {name} path INVALID! Expected {expected}, got {hops}")



if __name__ == "__main__":

    print("Starting WAN health check with MTR (TEST MODE)...")

    while True:

        check_path("PLDT_FIBER", PLDT_FIBER_TARGET)

        check_path("SmartBro_5G", SMARTBRO_5G_TARGET)

        time.sleep(10)  # run every 30s

