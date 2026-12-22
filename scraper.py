import os
import json
import time
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
SEEN_FILE = "seen_jobs.json"

MAX_ALERTS_PER_RUN = 15

# High-priority keywords tailored for B.Tech CSE / PG-DAC / Graduate govt & PSU exams
HIGH_MATCH_KEYWORDS = [
    "b.tech", "b.e", "computer", "software", "developer", "programmer",
    "cse", "it officer", "cdac", "nic", "nielit", "drdo", "isro",
    "gate", "psu", "ssc", "upsc", "rrb", "ibps", "sbi", "rbi",
    "nabard", "bhel", "ntpc", "ongc", "iocl", "sail", "gail", "bel",
    "hal", "ecil", "aai", "engineer", "analyst", "graduate", "apprentice"
]

# Skip irrelevant posts to reduce noise
EXCLUDE_KEYWORDS = [
    "staff nurse", "medical officer", "doctor", "mbbs", "dentist",
    "pharmacist", "ayurvedic", "homeopathic", "driver", "sweeper",
    "cook", "peon", "watchman", "gardener", "plumber", "carpenter",
    "anganwadi", "asha worker", "professor", "assistant professor"
]

IGNORE_PATTERNS = [
    "play.google.com", "whatsapp.com", "telegram", "facebook.com",
    "twitter.com", "instagram.com", "youtube.com", "linkedin.com",
    "user.freejobalert.com", "colleges.freejobalert.com", "google.com/preferences",
    "/latest-notifications/", "/government-jobs/", "/last-date-reminder/",
    "/search-jobs/", "/police-defence-jobs/", "/anganwadi-recruitment/",
    "/government-jobs-without-exams/", "register", "login", "privacy", "contact",
    "sarkariresult.com/page/", "sarkariresult.com/category/"
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}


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


def is_excluded(title):
    t = title.lower()
    return any(k in t for k in EXCLUDE_KEYWORDS)


def is_high_match(title):
    t = title.lower()
    return any(k in t for k in HIGH_MATCH_KEYWORDS)


def fetch_freejobalert():
    url = "https://www.freejobalert.com/latest-notifications/"
    jobs = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        for tr in soup.select("table tr"):
            a = tr.find("a", href=True)
            if not a:
                continue

            link = a["href"].strip()
            if not link.startswith("http"):
                continue
            if any(pat in link.lower() for pat in IGNORE_PATTERNS):
                continue
            if link.rstrip("/") in ("https://www.freejobalert.com", "http://www.freejobalert.com"):
                continue

            cells = [" ".join(td.get_text().split()) for td in tr.find_all("td")]
            if len(cells) >= 3:
                title = " | ".join(c for c in cells[:-1] if c and c.lower() != "get details")
            else:
                title = " ".join(a.get_text().split())

            if len(title) < 20 or is_excluded(title):
                continue

            jobs.append(("FreeJobAlert", title, link))
    except Exception as e:
        print(f"FreeJobAlert error: {e}")
    return jobs


def fetch_sarkariresult():
    url = "https://www.sarkariresult.com/latestjob/"
    jobs = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        for a in soup.select("#post ul li a[href], div.post ul li a[href], ul li a[href]"):
            link = a["href"].strip()
            title = " ".join(a.get_text().split())

            if not link.startswith("http"):
                continue
            if "sarkariresult.com" not in link.lower():
                continue
            if any(pat in link.lower() for pat in IGNORE_PATTERNS):
                continue
            if len(title) < 18 or is_excluded(title):
                continue

            jobs.append(("SarkariResult", title, link))
    except Exception as e:
        print(f"SarkariResult error: {e}")
    return jobs


def main():
    seen = load_seen_jobs()

    fja_jobs = fetch_freejobalert()
    sr_jobs = fetch_sarkariresult()
    print(f"FreeJobAlert: {len(fja_jobs)} | SarkariResult: {len(sr_jobs)}")

    # Health check alert if both portals fail or change layout
    if len(fja_jobs) == 0 and len(sr_jobs) == 0:
        send_telegram("⚠️ <b>Scraper Health Alert</b>\n\nBoth FreeJobAlert and SarkariResult returned 0 jobs. Site layout may have changed or access was blocked.")
        return

    all_jobs = []
    seen_in_page = set()
    for source, title, link in fja_jobs + sr_jobs:
        if link not in seen_in_page:
            seen_in_page.add(link)
            all_jobs.append((source, title, link))

    new_count = 0
    for source, title, link in all_jobs:
        if link not in seen:
            header = "🔥 <b>HIGH MATCH Job Alert</b>" if is_high_match(title) else "📢 <b>New Govt / State Job Alert</b>"
            msg = (
                f"{header} <i>({source})</i>\n\n"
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
