import os
import json
import hashlib
import requests
from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from urllib.parse import quote

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

HISTORY = Path("history.json")

SOURCES = {
    "ایران": [
        "https://getdaytrends.com/iran/",
        "https://trends24.in/iran/"
    ],
    "جهان": [
        "https://getdaytrends.com/",
        "https://trends24.in/"
    ]
}

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept-Language": "en-US,en;q=0.9"
}

def get_trends():
    results = []

    for region, sources in SOURCES.items():
        for url in sources:
            try:
                response = requests.get(
                    url,
                    headers=HEADERS,
                    timeout=20
                )
                response.raise_for_status()

                soup = BeautifulSoup(
                    response.text, "html.parser"
                )

                if "getdaytrends" in url:
                    links = soup.select(
                        "table.trends td.main a"
                    )
                else:
                    links = soup.select(
                        ".trend-card ol li a"
                    )

                trends = list(dict.fromkeys(
                    a.get_text(strip=True)
                    for a in links
                    if a.get_text(strip=True)
                ))

                print(
                    region, url,
                    "Trends found:", len(trends)
                )

                if trends:
                    for trend in trends[:20]:
                        results.append((region, trend, url))
                    break

            except requests.RequestException as e:
                print(
                    "Source error:",
                    url,
                    type(e).__name__,
                    str(e)
                )

    return results

def send_telegram(text):
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={
                "chat_id": CHAT_ID,
                "text": text,
                "disable_web_page_preview": True
            },
            timeout=30
        )

        data = response.json()

        if data.get("ok"):
            print("Post sent successfully")
            return True

        print(
            "Telegram error:",
            data.get("error_code"),
            data.get("description")
        )

    except (requests.RequestException, ValueError):
        print("Telegram connection failed")

    return False

def main():
    history = (
        json.loads(HISTORY.read_text())
        if HISTORY.exists() else {}
    )

    now = datetime.now(timezone.utc).timestamp()

    history = {
        k: v for k, v in history.items()
        if now - v < 86400
    }

    trends = get_trends()

    if not trends:
        raise SystemExit(
            "ERROR: All trend sources unavailable"
        )

    for region, trend, source in trends:

        key = hashlib.sha256(
            trend.casefold().encode()
        ).hexdigest()

        if key in history:
            continue

        link = "https://x.com/search?q=" + quote(trend)

        text = (
            "🔥 خبر گشت | ترند توییتر\n\n"
            f"🌐 محدوده: {region}\n"
            f"📢 موضوع داغ: {trend}\n\n"
            "این موضوع در فهرست ترندها ثبت شده است.\n"
            "صحت ادعاهای مرتبط هنوز تایید نشده است.\n\n"
            f"🔗 مشاهده توییت‌ها:\n{link}\n\n"
            f"📌 منبع ترند: {source}\n\n"
            "📡 خبر گشت"
        )

        if send_telegram(text):
            history[key] = now
            HISTORY.write_text(json.dumps(history))
            return

        raise SystemExit("Telegram delivery failed")

    print("No new trend available")

if __name__ == "__main__":
    main()
        
