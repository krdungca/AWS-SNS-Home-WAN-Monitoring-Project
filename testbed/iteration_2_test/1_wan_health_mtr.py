import subprocess
import time
import threading

# -----------------------------
# Targets
# -----------------------------
PLDT_FIBER_TARGET = "8.8.8.8"
SMARTBRO_5G_TARGET = "1.1.1.1"

WAN_TARGETS = {
    "PLDT_FIBER": PLDT_FIBER_TARGET,
    "SmartBro_5G": SMARTBRO_5G_TARGET
}

# Expected paths (first 3 hops for MTR validation)
EXPECTED_PATHS = {
    "PLDT_FIBER": ["172.31.120.1", "192.168.0.1", "192.168.1.1"],
    "SmartBro_5G": ["172.31.120.1", "192.168.0.1", "192.168.2.1"]
}

# Failure counters
ping_fail_counts = {wan: 0 for wan in WAN_TARGETS}
mtr_fail_counts = {wan: 0 for wan in WAN_TARGETS}

FAIL_THRESHOLD = 5  # after 5 consecutive fails, trigger alert

# -----------------------------
# Ping-based reachability check
# -----------------------------
def run_ping(target):
    """Ping target once, return True if reachable."""
    try:
        result = subprocess.run(
            ["ping", "-4", "-c", "1", "-W", "1", target],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return result.returncode == 0
    except Exception as e:
        print(f"Error running ping to {target}: {e}")
        return False

def check_ping(name, target):
    """Check reachability via ping with fail counter."""
    reachable = run_ping(target)
    if reachable:
        print(f"{name} PING VALID (reachable {target}).")
        ping_fail_counts[name] = 0
    else:
        ping_fail_counts[name] += 1
        print(f"{name} PING FAIL (target {target}). Fail count = {ping_fail_counts[name]}")
        if ping_fail_counts[name] >= FAIL_THRESHOLD:
            print(f"[TEST MODE] Would send SNS alert: {name} ping failed {FAIL_THRESHOLD} times in a row!")

def ping_loop():
    while True:
        for name, target in WAN_TARGETS.items():
            check_ping(name, target)
        time.sleep(5)  # ping interval

# -----------------------------
# MTR-based path validation
# -----------------------------
def run_mtr(target):
    """Run MTR once and return list of hops (IPv4, no DNS)."""
    try:
        result = subprocess.run(
            ["mtr","-n", "-r", "-c", "1", "-4", target],
            capture_output=True,
            text=True,
            check=True
        )
        hops = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] != "???":
                hops.append(parts[1])
        return hops[2:]  # skip timestamp + hostname
    except Exception as e:
        print(f"Error running mtr to {target}: {e}")
        return []

def check_path(name, target):
    """Check if the observed path matches expected hops and reaches target."""
    expected = EXPECTED_PATHS[name]
    hops = run_mtr(target)

    print(f"{name} MTR observed hops: {hops}")

    reached_target = (len(hops) > 0 and hops[-1] == target)
    path_valid = (len(hops) >= 3 and hops[0:3] == expected)

    if reached_target and path_valid:
        print(f"{name} MTR VALID (reached {target} with expected first hops).")
        mtr_fail_counts[name] = 0
    else:
        mtr_fail_counts[name] += 1
        print(f"{name} MTR INVALID (expected first hops {expected}, target {target}). Fail count = {mtr_fail_counts[name]}")
        if mtr_fail_counts[name] >= FAIL_THRESHOLD:
            print(f"[TEST MODE] Would send SNS alert: {name} path failed {FAIL_THRESHOLD} times in a row!")

def mtr_loop():
    while True:
        for name, target in WAN_TARGETS.items():
            check_path(name, target)
        time.sleep(7)  # MTR interval

# -----------------------------
# Main
# -----------------------------
if __name__ == "__main__":
    print("Starting WAN health check with Ping + MTR (TEST MODE)...")

    # Run ping and MTR loops in parallel threads
    ping_thread = threading.Thread(target=ping_loop, daemon=True)
    mtr_thread = threading.Thread(target=mtr_loop, daemon=True)

    ping_thread.start()
    mtr_thread.start()

    # Keep main thread alive
    while True:
        time.sleep(1)
