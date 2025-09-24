import subprocess
import time
import boto3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# AWS SNS Config
SNS_TOPIC_ARN = "arn:aws:sns:ap-southeast-1:260866268499:home-wan-alerts"
AWS_REGION = "ap-southeast-1"

# Targets per WAN
PLDT_FIBER_TARGETS = ["8.8.8.8", "1.0.0.1"]       # Google + Cloudflare secondary
SmartBro_5G_TARGETS = ["1.1.1.1", "8.8.4.4"]      # Cloudflare primary + Google secondary

# Ping settings
PING_COUNT = "2"     # send 2 packets
PING_TIMEOUT = "2"   # wait 2 seconds per packet

# AWS SNS client
sns_client = boto3.client("sns", region_name=AWS_REGION)

# Track WAN states (True = down, False = up)
pldt_down = False
smartbro_down = False

# --- Simple Logging Setup ---
LOG_FILE = Path.home() / "wan_health.log"

def log_line(message):
    """Append a line to the log file with timestamp."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a") as f:
        f.write(f"{timestamp} | {message}\n")


def ping_host(host):
    """Ping a host and return True if reachable."""
    try:
        result = subprocess.run(
            ["ping", "-c", PING_COUNT, "-W", PING_TIMEOUT, host],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return result.returncode == 0
    except Exception as e:
        print(f"Error pinging {host}: {e}")
        log_line(f"Error pinging {host}: {e}")
        return False


def check_targets(targets):
    """Return True if at least one target is reachable."""
    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        results = list(executor.map(ping_host, targets))
    return any(results)  # WAN is UP if any target responds


# def send_sns_alert(message):
#     """Send an SNS alert immediately."""
#     try:
#         sns_client.publish(
#             TopicArn=SNS_TOPIC_ARN,
#             Message=message,
#             Subject="WAN Alert"
#         )
#         print(f"[SNS] Alert sent: {message}")
#         log_line(f"[SNS] Alert sent: {message}")
#     except Exception as e:
#         print(f"[SNS] Failed to send alert: {e}")
#         log_line(f"[SNS] Failed to send alert: {e}")


def check_wans():
    global pldt_down, smartbro_down

    pldt_status = check_targets(PLDT_FIBER_TARGETS)
    smartbro_status = check_targets(SmartBro_5G_TARGETS)

    status_line = f"PLDT_FIBER: {'UP' if pldt_status else 'DOWN'} | SmartBro_5G: {'UP' if smartbro_status else 'DOWN'}"
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {status_line}")
    log_line(status_line)

    # PLDT_FIBER alerts — only send on state change
    if not pldt_status and not pldt_down:
        pldt_down = True
        print("[TEST MODE] Would send SNS alert: PLDT_FIBER is down! Switching to backup...")
        log_line("[TEST MODE] Would send SNS alert: PLDT_FIBER is down! Switching to backup...")
        # send_sns_alert("PLDT_FIBER is down! Switching to backup...\nRunning on data-consumption mode!\nPlease conserve data (Huwag magbabad sa videos)! Limited lang po internet.")
    elif pldt_status and pldt_down:
        pldt_down = False
        print("[TEST MODE] Would send SNS alert: PLDT_FIBER is back online.")
        log_line("[TEST MODE] Would send SNS alert: PLDT_FIBER is back online.")
        # send_sns_alert("PLDT_FIBER is back online.\nUnlimited mode activated.")

    # SmartBro_5G alerts — only send on state change
    if not smartbro_status and not smartbro_down:
        smartbro_down = True
        print("[TEST MODE] Would send SNS alert: SmartBro_5G is down!")
        log_line("[TEST MODE] Would send SNS alert: SmartBro_5G is down!")
        # send_sns_alert("SmartBro_5G is down!\nLast resort! PLDT-Fiber only running internet!")
    elif smartbro_status and smartbro_down:
        smartbro_down = False
        print("[TEST MODE] Would send SNS alert: SmartBro_5G is back online.")
        log_line("[TEST MODE] Would send SNS alert: SmartBro_5G is back online.")
        # send_sns_alert("SmartBro_5G is back online.\nBack-up internet is ready.")


if __name__ == "__main__":
    print("Starting WAN health check (TEST MODE)...")
    log_line("Starting WAN health check (TEST MODE)...")
    while True:
        check_wans()
        time.sleep(5)
