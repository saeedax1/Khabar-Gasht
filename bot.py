
import os
import json
import requests
import hashlib
from pathlib import Path
from datetime import datetime, timezone

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

HISTORY = Path("history.json")

SOURCES = [
    ("ایران", "https://trends24.in/iran/"),
    ("جهان", "https://trends24.in/")
]

from bs4 import BeautifulSoup
from urllib.parse import quote

def get_trends():
    results = []
    for region, url in SOURCES:
        try:
            response = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=30
            )
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            card = soup.select_one(".trend-card")
            if card:
                for link in card.select("ol li a")[:15]:
                    trend = link.get_text(strip=True)
                    if trend:
                        results.append((region, trend))
        except requests.RequestException:
            print("Trend source unavailable:", region)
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
        return response.ok and response.json().get("ok", False)
    except (requests.RequestException, ValueError):
        return False

def main():
    history = json.loads(HISTORY.read_text()) if HISTORY.exists() else {}
    now = datetime.now(timezone.utc).timestamp()

    history = {
        key: value for key, value in history.items()
        if now - value < 86400
    }

    trends = get_trends()

    for region, trend in trends:
        key = hashlib.sha256(
            trend.casefold().encode()
        ).hexdigest()

        if key in history:
            continue

        url = "https://x.com/search?q=" + quote(trend)

        text = (
            "🔥 خبر گشت | ترند توییتر\n\n"
            f"📍 محدوده: {region}\n"
            f"📢 موضوع داغ: {trend}\n\n"
            "این موضوع در فهرست ترندها دیده شده است.\n"
            "صحت ادعاهای مرتبط هنوز تایید نشده است.\n\n"
            f"🔗 مشاهده توییت‌ها:\n{url}\n\n"
            "📡 خبر گشت"
        )

        if send_telegram(text):
            history[key] = now
            HISTORY.write_text(json.dumps(history))
            print("Post sent successfully")
            return

        raise SystemExit("Telegram delivery failed")

    print("No new trend available")

if __name__ == "__main__":
    main()
  
