import subprocess
import time
import threading
import logging
from datetime import datetime, timezone, timedelta
import boto3
from botocore.exceptions import ClientError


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

# Track when WAN last changed state
state_since = {wan: time.time() for wan in WAN_TARGETS}

FAIL_THRESHOLD = 5
RECOVER_THRESHOLD = 5

# -----------------------------

# Logging setup

# -----------------------------


# Event logger (state changes only)

logging.basicConfig(

    filename="wan_health.log",

    level=logging.INFO,

    format="%(asctime)s [%(levelname)s] %(message)s",

)

logger = logging.getLogger("wan_health")



# Detailed table logger (full snapshots)

table_logger = logging.getLogger("wan_health_table")

table_handler = logging.FileHandler("wan_health_table_detailed.log")

table_handler.setFormatter(logging.Formatter("%(asctime)s\n%(message)s\n"))

table_logger.addHandler(table_handler)

table_logger.setLevel(logging.INFO)


# -----------------------------

# AWS SNS client

# -----------------------------

sns = boto3.client("sns", region_name="ap-southeast-1")



# Replace with your actual SNS Topic ARN
SNS_TOPIC_ARN = "arn:aws:sns:ap-southeast-1:260866268499:home-wan-alerts"


# -----------------------------
# SNS helper
# -----------------------------
def send_sns_alert(message):
    """Send an SNS alert with a consistent subject line."""
    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Message=message,
            Subject="WAN Alert"   # ensures emails thread together
        )
        print(f"[SNS] Alert sent: {message}")
        logger.info(f"[SNS] Alert sent: {message}")
    except ClientError as e:
        print(f"[SNS] Failed to send alert: {e}")
        logger.error(f"[SNS] Failed to send alert: {e}")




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
    global wan_status, last_alert_time, state_since
    now = time.time()

    if mtr_fail_counts[name] >= FAIL_THRESHOLD:
        if wan_status[name] != "DOWN" and (now - last_alert_time[name] >= COOLDOWN):
            wan_status[name] = "DOWN"
            last_alert_time[name] = now
            state_since[name] = now
            msg = f"{name} is DOWN"
            print(f"[SNS ALERT] {msg}")
            logger.warning(msg)
            send_sns_alert(msg)



    elif mtr_recover_counts[name] >= RECOVER_THRESHOLD:
        if wan_status[name] != "UP" and (now - last_alert_time[name] >= COOLDOWN):
            wan_status[name] = "UP"
            last_alert_time[name] = now
            state_since[name] = now
            msg = f"{name} is UP"
            print(f"[SNS ALERT] {msg}")
            logger.info(msg)
            send_sns_alert(msg)

# -----------------------------
# Helper: format duration
# -----------------------------
def format_duration(seconds):
    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}h{m}m{s}s"
    elif m > 0:
        return f"{m}m{s}s"
    else:
        return f"{s}s"

# -----------------------------
# Pretty table output
# -----------------------------
def print_status_table():
    ph_tz = timezone(timedelta(hours=8))
    now = datetime.now(ph_tz)
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M:%S.%f")[:-3]

    GREEN = "\033[92m"
    RED = "\033[91m"
    RESET = "\033[0m"

    lines = []
    lines.append("+------------+---------------+---------------+------+-----+-----+-----+--------+--------------+---------------------------+")
    lines.append("| Date       | Time          | WAN           | PING | MTR | PF  | MF  | State  | Duration     | Last State Change         |")
    lines.append("+------------+---------------+---------------+------+-----+-----+-----+--------+--------------+---------------------------+")

    for name in WAN_TARGETS:
        ping_status = "OK" if ping_fail_counts[name] == 0 else "X"
        mtr_status = "OK" if mtr_fail_counts[name] == 0 else "X"
        state = wan_status[name]

        # Pad first, then colorize for console
        state_text = f"{state:<6}"
        if state == "UP":
            state_colored = f"{GREEN}{state_text}{RESET}"
        else:
            state_colored = f"{RED}{state_text}{RESET}"

        duration = format_duration(time.time() - state_since[name])
        duration_str = f"{state}/{duration}"
        last_change_dt = datetime.fromtimestamp(state_since[name], ph_tz)
        last_change_str = last_change_dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        lines.append(
            f"| {date_str:<10} | {time_str:<13} | {name:<13} | "
            f"{ping_status:<4} | {mtr_status:<3} | {ping_fail_counts[name]:<3} | "
            f"{mtr_fail_counts[name]:<3} | {state_colored} | {duration_str:<12} | {last_change_str:<25} |"
        )

    lines.append("+------------+---------------+---------------+------+-----+-----+-----+--------+--------------+---------------------------+\n")

    # Print to console (with colors)
    for line in lines:
        print(line)

    # Log to detailed file (strip ANSI colors)
    clean_lines = [line.replace(GREEN, "").replace(RED, "").replace(RESET, "") for line in lines]
    table_logger.info("\n".join(clean_lines))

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
