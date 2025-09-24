import subprocess
import time
import boto3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

# AWS SNS Config
SNS_TOPIC_ARN = "arn:aws:sns:ap-southeast-1:260866268499:home-wan-alerts"
AWS_REGION = "ap-southeast-1"

# Targets per WAN
PLDT_FIBER_TARGETS = ["8.8.8.8", "1.0.0.1"]       # Google + Cloudflare secondary
SmartBro_5G_TARGETS = ["1.1.1.1", "8.8.4.4"]      # Cloudflare primary + Google secondary

# Ping settings
PING_COUNT = 3      # send 3 packets per target
PING_TIMEOUT = "2"  # wait 2 seconds per packet

# Thresholds for declaring down/up (5 × 5s = 25s)
FAIL_THRESHOLD = 5
RECOVER_THRESHOLD = 5

# AWS SNS client
sns_client = boto3.client("sns", region_name=AWS_REGION)

# Track WAN states and counters
pldt_down = False
smartbro_down = False
pldt_fail_count = 0
pldt_success_count = 0
smartbro_fail_count = 0
smartbro_success_count = 0

# --- Simple Logging Setup ---
LOG_FILE = Path.home() / "wan_health.log"

def log_line(message):
    """Append a line to the log file with Philippine time timestamp."""
    timestamp = time.strftime(
        "%Y-%m-%d %H:%M:%S",
        time.localtime(time.mktime(
            time.gmtime(time.time() + 8*3600)  # UTC+8 shift for PH time
        ))
    )
    with open(LOG_FILE, "a") as f:
        f.write(f"{timestamp} | {message}\n")


def ping_host(host):
    """Ping a host with multiple packets and return (success_count, fail_count)."""
    try:
        result = subprocess.run(
            ["ping", "-c", str(PING_COUNT), "-W", PING_TIMEOUT, host],
            capture_output=True,
            text=True
        )
        success = 0
        fail = 0
        # Parse output lines for "bytes from"
        for line in result.stdout.splitlines():
            if "bytes from" in line:
                success += 1
        fail = PING_COUNT - success
        return success, fail
    except Exception as e:
        print(f"Error pinging {host}: {e}")
        log_line(f"Error pinging {host}: {e}")
        return 0, PING_COUNT


def check_targets(targets):
    """Return (status, total_success, total_fail)."""
    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        results = list(executor.map(ping_host, targets))
    total_success = sum(s for s, f in results)
    total_fail = sum(f for s, f in results)
    return (total_success > 0, total_success, total_fail)


def send_sns_alert(message):
    """Send an SNS alert immediately."""
    try:
        sns_client.publish(
            TopicArn=SNS_TOPIC_ARN,
            Message=message,
            Subject="WAN Alert"
        )
        print(f"[SNS] Alert sent: {message}")
        log_line(f"[SNS] Alert sent: {message}")
    except Exception as e:
        print(f"[SNS] Failed to send alert: {e}")
        log_line(f"[SNS] Failed to send alert: {e}")


def check_wans():
    global pldt_down, smartbro_down
    global pldt_fail_count, pldt_success_count
    global smartbro_fail_count, smartbro_success_count

    pldt_status, pldt_success, pldt_fail = check_targets(PLDT_FIBER_TARGETS)
    smartbro_status, smartbro_success, smartbro_fail = check_targets(SmartBro_5G_TARGETS)

    status_line = (
        f"PLDT_FIBER: {'UP' if pldt_status else 'DOWN'} "
        f"(success={pldt_success}, fail={pldt_fail}) | "
        f"SmartBro_5G: {'UP' if smartbro_status else 'DOWN'} "
        f"(success={smartbro_success}, fail={smartbro_fail})"
    )
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {status_line}")
    log_line(status_line)

    # --- PLDT logic ---
    if not pldt_status:
        pldt_fail_count += 1
        pldt_success_count = 0
        if not pldt_down and pldt_fail_count >= FAIL_THRESHOLD:
            pldt_down = True
            send_sns_alert(
                "PLDT_FIBER is down! Switching to backup...\n"
                "Running on data-consumption mode!\n"
                "Please conserve data (Huwag magbabad sa videos)! Limited lang po internet."
            )
    else:
        pldt_success_count += 1
        pldt_fail_count = 0
        if pldt_down and pldt_success_count >= RECOVER_THRESHOLD:
            pldt_down = False
            send_sns_alert("PLDT_FIBER is back online.\nUnlimited mode activated.")

    # --- SmartBro logic ---
    if not smartbro_status:
        smartbro_fail_count += 1
        smartbro_success_count = 0
        if not smartbro_down and smartbro_fail_count >= FAIL_THRESHOLD:
            smartbro_down = True
            send_sns_alert("SmartBro_5G is down!\nLast resort! PLDT-Fiber only running internet!")
    else:
        smartbro_success_count += 1
        smartbro_fail_count = 0
        if smartbro_down and smartbro_success_count >= RECOVER_THRESHOLD:
            smartbro_down = False
            send_sns_alert("SmartBro_5G is back online.\nBack-up internet is ready.")


if __name__ == "__main__":
    print("Starting WAN health check...")
    log_line("Starting WAN health check...")
    while True:
        check_wans()
        time.sleep(5)  # 5s interval
