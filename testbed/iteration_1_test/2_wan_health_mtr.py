import subprocess
import time

# Targets
PLDT_FIBER_TARGET = "8.8.8.8"
SMARTBRO_5G_TARGET = "1.1.1.1"

# Expected paths (first 3 hops)
EXPECTED_PATHS = {
    "PLDT_FIBER": ["172.31.120.1", "192.168.0.1", "192.168.1.1"],
    "SmartBro_5G": ["172.31.120.1", "192.168.0.1", "192.168.2.1"]
}

# Failure counters
fail_counts = {
    "PLDT_FIBER": 0,
    "SmartBro_5G": 0
}

FAIL_THRESHOLD = 5  # after 5 consecutive fails, trigger alert

def run_mtr(target):
    """Run MTR once and return list of hops."""
    try:
        result = subprocess.run(
            ["mtr","-n", "-r", "-c", "1","-4", target],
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
    except Exception as e:
        print(f"Error running mtr to {target}: {e}")
        return []

def check_path(name, target):
    """Check if the observed path matches expected hops and reaches target."""
    expected = EXPECTED_PATHS[name]
    hops = run_mtr(target)

    print(f"{name} observed hops: {hops}")

    # Check if we reached the target
    reached_target = (len(hops) > 0 and hops[-1] == target)

    # Check if first 3 hops match expected
    path_valid = (len(hops) >= 3 and hops[0:3] == expected)

    if reached_target and path_valid:
        print(f"{name} path VALID (reached {target} with expected first hops).")
        fail_counts[name] = 0  # reset fail counter
    else:
        fail_counts[name] += 1
        print(f"{name} path INVALID (expected first hops {expected}, target {target}). Fail count = {fail_counts[name]}")
        if fail_counts[name] >= FAIL_THRESHOLD:
            print(f"[TEST MODE] Would send SNS alert: {name} path failed {FAIL_THRESHOLD} times in a row!")

if __name__ == "__main__":
    print("Starting WAN health check with MTR (TEST MODE)...")
    while True:
        check_path("PLDT_FIBER", PLDT_FIBER_TARGET)
        check_path("SmartBro_5G", SMARTBRO_5G_TARGET)
        time.sleep(3)  # run every 30s
