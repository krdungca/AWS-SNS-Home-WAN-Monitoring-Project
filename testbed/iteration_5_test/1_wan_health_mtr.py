import subprocess
import time
import threading
from datetime import datetime

# -----------------------------
# Targets (two per WAN)
# -----------------------------
WAN_TARGETS = {
    "PLDT_FIBER": ["8.8.8.8", "8.8.4.4"],
    "SmartBro_5G": ["1.1.1.1", "1.0.0.1"]
}

# Expected paths (first 3 hops for MTR validation)
EXPECTED_PATHS = {
    "PLDT_FIBER": ["172.31.120.1", "192.168.0.1", "192.168.1.1"],
    "SmartBro_5G": ["172.31.120.1", "192.168.0.1", "192.168.2.1"]
}

# Counters
ping_fail_counts = {wan: 0 for wan in WAN_TARGETS}
mtr_fail_counts = {wan: 0 for wan in WAN_TARGETS}
ping_recover_counts = {wan: 0 for wan in WAN_TARGETS}
mtr_recover_counts = {wan: 0 for wan in WAN_TARGETS}

# WAN status
wan_status = {wan: "UP" for wan in WAN_TARGETS}

# Cooldown tracking
last_alert_time = {wan: 0 for wan in WAN_TARGETS}
COOLDOWN = 30  # seconds

FAIL_THRESHOLD = 5
RECOVER_THRESHOLD = 5

# -----------------------------
# Ping-based reachability check
# -----------------------------
def run_ping(target):
    try:
        result = subprocess.run(
            ["ping", "-4", "-c", "1", "-W", "1", target],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return result.returncode == 0
    except Exception:
        return False

def check_ping(name, targets):
    reachable = any(run_ping(t) for t in targets)
    if reachable:
        ping_fail_counts[name] = 0
        ping_recover_counts[name] += 1
    else:
        ping_fail_counts[name] += 1
        ping_recover_counts[name] = 0

# -----------------------------
# MTR-based path validation
# -----------------------------
def run_mtr(target):
    try:
        result = subprocess.run(
            ["mtr", "-r", "-n", "-c", "1", "-4", target],
            capture_output=True,
            text=True,
            check=True
        )
        hops = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] != "???":
                hops.append(parts[1])
        return hops[2:]
    except Exception:
        return []

def check_path(name, targets):
    expected = EXPECTED_PATHS[name]
    valid = False
    for target in targets:
        hops = run_mtr(target)
        reached_target = (len(hops) > 0 and hops[-1] == target)
        path_valid = (len(hops) >= 3 and hops[0:3] == expected)
        if reached_target and path_valid:
            valid = True
            break

    if valid:
        mtr_fail_counts[name] = 0
        mtr_recover_counts[name] += 1
    else:
        mtr_fail_counts[name] += 1
        mtr_recover_counts[name] = 0

# -----------------------------
# State management (MTR-driven)
# -----------------------------
def evaluate_status(name):
    global wan_status, last_alert_time
    now = time.time()

    if mtr_fail_counts[name] >= FAIL_THRESHOLD:
        if wan_status[name] != "DOWN" and (now - last_alert_time[name] >= COOLDOWN):
            wan_status[name] = "DOWN"
            last_alert_time[name] = now
            print(f"[SNS ALERT] {name} is down")

    elif mtr_recover_counts[name] >= RECOVER_THRESHOLD:
        if wan_status[name] != "UP" and (now - last_alert_time[name] >= COOLDOWN):
            wan_status[name] = "UP"
            last_alert_time[name] = now
            print(f"[SNS ALERT] {name} is back online")

# -----------------------------
# Pretty table output with date + time
# -----------------------------
def print_status_table():
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M:%S.%f")[:-3]  # HH:MM:SS.mmm
    print("+------------+---------------+-------------+------------+------------+-------------+-------------+--------+")
    print("| Date       | Time          | WAN         | PING       | MTR        | PingFails   | MTRFails    | State  |")
    print("+------------+---------------+-------------+------------+------------+-------------+-------------+--------+")
    for name in WAN_TARGETS:
        ping_status = "VALID" if ping_fail_counts[name] == 0 else "FAIL"
        mtr_status = "VALID" if mtr_fail_counts[name] == 0 else "INVALID"
        state = wan_status[name]
        print(f"| {date_str:<10} | {time_str:<13} | {name:<11} | {ping_status:<10} | {mtr_status:<10} | {ping_fail_counts[name]:<11} | {mtr_fail_counts[name]:<11} | {state:<6} |")
    print("+------------+---------------+-------------+------------+------------+-------------+-------------+--------+\n")

# -----------------------------
# Loops
# -----------------------------
def ping_loop():
    while True:
        for name, targets in WAN_TARGETS.items():
            check_ping(name, targets)
        time.sleep(5)

def mtr_loop():
    while True:
        for name, targets in WAN_TARGETS.items():
            check_path(name, targets)
            evaluate_status(name)
        print_status_table()
        time.sleep(7)

# -----------------------------
# Main
# -----------------------------
if __name__ == "__main__":
    print("Starting WAN health check with Ping + MTR (TEST MODE)...")

    ping_thread = threading.Thread(target=ping_loop, daemon=True)
    mtr_thread = threading.Thread(target=mtr_loop, daemon=True)

    ping_thread.start()
    mtr_thread.start()

    while True:
        time.sleep(1)
