import os
import json
import time
import requests
from bs4 import BeautifulSoup

# Loaded securely from GitHub Secrets
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
SEEN_FILE = "seen_jobs.json"

TARGET_URL = "https://www.freejobalert.com/latest-notifications/"

# Empty list [] = ALL India + ALL State exam notifications (no filter)
KEYWORDS = []

# Safety cap per run so Telegram doesn't flood you on the very first run
MAX_ALERTS_PER_RUN = 15


def load_seen_jobs():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_seen_jobs(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(seen)[-1000:], f, indent=2)


def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    requests.post(url, data=payload, timeout=15)


def fetch_jobs():
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    resp = requests.get(TARGET_URL, headers=headers, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    jobs = []
    seen_in_page = set()
    for a in soup.find_all("a", href=True):
        title = " ".join(a.get_text().split())
        link = a["href"]

        if len(title) < 18 or not link.startswith("http"):
            continue

        if link in seen_in_page:
            continue

        if KEYWORDS and not any(k.lower() in title.lower() for k in KEYWORDS):
            continue

        seen_in_page.add(link)
        jobs.append((title, link))
    return jobs


def main():
    seen = load_seen_jobs()
    jobs = fetch_jobs()
    new_count = 0

    for title, link in jobs:
        if link not in seen:
            msg = (
                f"📢 <b>New Govt / State Job Alert</b>\n\n"
                f"{title}\n\n"
                f"🔗 <a href='{link}'>View Notification</a>"
            )
            send_telegram(msg)
            seen.add(link)
            new_count += 1
            time.sleep(0.5)  # Respect Telegram rate limits

            if new_count >= MAX_ALERTS_PER_RUN:
                break

    if new_count > 0:
        save_seen_jobs(seen)
        print(f"Sent {new_count} new job alert(s).")
    else:
        print("No new jobs found.")


if __name__ == "__main__":
    main()
