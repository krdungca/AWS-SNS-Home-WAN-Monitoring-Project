import subprocess
import time
import threading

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
    """Ping multiple targets, success if any responds."""
    reachable = any(run_ping(t) for t in targets)
    if reachable:
        print(f"{name} PING VALID (reachable {targets}).")
        ping_fail_counts[name] = 0
        ping_recover_counts[name] += 1
    else:
        ping_fail_counts[name] += 1
        ping_recover_counts[name] = 0
        print(f"{name} PING FAIL (targets {targets}). Fail count = {ping_fail_counts[name]}")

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
    """MTR check: success if any target path is valid."""
    expected = EXPECTED_PATHS[name]
    valid = False
    for target in targets:
        hops = run_mtr(target)
        print(f"{name} MTR observed hops to {target}: {hops}")
        reached_target = (len(hops) > 0 and hops[-1] == target)
        path_valid = (len(hops) >= 3 and hops[0:3] == expected)
        if reached_target and path_valid:
            valid = True
            break

    if valid:
        print(f"{name} MTR VALID (path correct to one of {targets}).")
        mtr_fail_counts[name] = 0
        mtr_recover_counts[name] += 1
    else:
        mtr_fail_counts[name] += 1
        mtr_recover_counts[name] = 0
        print(f"{name} MTR INVALID (expected first hops {expected}). Fail count = {mtr_fail_counts[name]}")

# -----------------------------
# State management (MTR-driven)
# -----------------------------
def evaluate_status(name):
    global wan_status, last_alert_time
    now = time.time()

    # DOWN condition: only MTR fail counts
    if mtr_fail_counts[name] >= FAIL_THRESHOLD:
        if wan_status[name] != "DOWN" and (now - last_alert_time[name] >= COOLDOWN):
            wan_status[name] = "DOWN"
            last_alert_time[name] = now
            print(f"[SNS ALERT] {name} is down")

    # UP condition: only MTR recover counts
    elif mtr_recover_counts[name] >= RECOVER_THRESHOLD:
        if wan_status[name] != "UP" and (now - last_alert_time[name] >= COOLDOWN):
            wan_status[name] = "UP"
            last_alert_time[name] = now
            print(f"[SNS ALERT] {name} is back online")

# -----------------------------
# Loops
# -----------------------------
def ping_loop():
    while True:
        for name, targets in WAN_TARGETS.items():
            check_ping(name, targets)
            # no alerting here, just counters
        time.sleep(5)

def mtr_loop():
    while True:
        for name, targets in WAN_TARGETS.items():
            check_path(name, targets)
            evaluate_status(name)  # alerts driven by MTR only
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
