import os
import json
import time
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
SEEN_FILE = "seen_jobs.json"

TARGET_URL = "https://www.freejobalert.com/latest-notifications/"

# Empty list [] = ALL India + ALL State exam notifications
KEYWORDS = []

MAX_ALERTS_PER_RUN = 15

# Ignore site navigation, social, and app links
IGNORE_PATTERNS = [
    "play.google.com", "whatsapp.com", "telegram", "facebook.com",
    "twitter.com", "instagram.com", "youtube.com", "linkedin.com",
    "user.freejobalert.com", "colleges.freejobalert.com", "google.com/preferences",
    "/latest-notifications/", "/government-jobs/", "/last-date-reminder/",
    "/search-jobs/", "/police-defence-jobs/", "/anganwadi-recruitment/",
    "/government-jobs-without-exams/", "register", "login", "privacy", "contact"
]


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
    r = requests.post(url, data=payload, timeout=15)
    if not r.ok:
        print(f"Telegram API error {r.status_code}: {r.text}")
    return r.ok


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

    # Only look inside content tables where actual job rows live
    for tr in soup.select("table tr"):
        a = tr.find("a", href=True)
        if not a:
            continue

        link = a["href"].strip()
        if not link.startswith("http"):
            continue

        # Skip junk/navigation URLs
        if any(pat in link.lower() for pat in IGNORE_PATTERNS):
            continue

        # Skip bare homepage links
        if link.rstrip("/") in ("https://www.freejobalert.com", "http://www.freejobalert.com"):
            continue

        # Grab full row text (Board + Post + Qualification) for a clear alert
        cells = [" ".join(td.get_text().split()) for td in tr.find_all("td")]
        if len(cells) >= 3:
            title = " | ".join(c for c in cells[:-1] if c and c.lower() != "get details")
        else:
            title = " ".join(a.get_text().split())

        if len(title) < 20 or link in seen_in_page:
            continue

        if KEYWORDS and not any(k.lower() in title.lower() for k in KEYWORDS):
            continue

        seen_in_page.add(link)
        jobs.append((title, link))

    return jobs


def main():
    seen = load_seen_jobs()
    jobs = fetch_jobs()
    print(f"Found {len(jobs)} real job link(s) on page.")
    new_count = 0

    for title, link in jobs:
        if link not in seen:
            msg = (
                f"📢 <b>New Govt / State Job Alert</b>\n\n"
                f"{title}\n\n"
                f"🔗 <a href='{link}'>View Notification</a>"
            )
            if send_telegram(msg):
                seen.add(link)
                new_count += 1
                time.sleep(0.5)

            if new_count >= MAX_ALERTS_PER_RUN:
                break

    if new_count > 0:
        save_seen_jobs(seen)
        print(f"Sent {new_count} new job alert(s).")
    else:
        print("No new jobs found.")


if __name__ == "__main__":
    main()
