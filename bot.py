
import os
import json
import hashlib
import requests
import re
import time
from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from urllib.parse import quote
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

HISTORY = Path("history.json")

NEWS = {
    "تسنیم": "https://www.tasnimnews.com/fa/rss/feed/0/8/0",
    "فارس": "https://www.farsnews.ir/rss",
    "مهر": "https://www.mehrnews.com/rss",
    "ایرنا": "https://www.irna.ir/rss",
    "ایسنا": "https://www.isna.ir/rss",
    "خبرآنلاین": "https://www.khabaronline.ir/rss",
    "انتخاب": "https://www.entekhab.ir/fa/rss/allnews",
    "ورزش سه": "https://www.varzesh3.com/rss/all"
}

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
    "User-Agent": "Mozilla/5.0"
}

def clean(text):
    return BeautifulSoup(
        text, "html.parser"
    ).get_text(" ", strip=True)

def make_key(text):
    text = text.casefold()
    text = text.replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"[\W_]+", "", text)
    return hashlib.sha256(text.encode()).hexdigest()

def read_feed(source):
    name, url = source
    results = []

    try:
        response = requests.get(
            url, headers=HEADERS, timeout=20
        )
        response.raise_for_status()

        soup = BeautifulSoup(
            response.content, "html.parser"
        )

        for item in soup.find_all("item")[:20]:

            def field(tag):
                node = item.find(tag)
                return node.get_text(strip=True) if node else ""

            title = clean(field("title"))
            link = field("link")
            desc = clean(field("description"))
            date = field("pubdate")

            if not title or not link or not date:
                continue

            try:
                stamp = parsedate_to_datetime(
                    date
                ).timestamp()
            except Exception:
                continue

            age = time.time() - stamp

            if age > 21600 or age < -300:
                continue

            image = ""

            for tag in item.find_all(
                ["enclosure", "media:content", "media:thumbnail"]
            ):
                candidate = tag.get("url", "")
                kind = tag.get("type", "")

                if candidate and (
                    kind.startswith("image/")
                    or tag.name == "media:thumbnail"
                    or re.search(
                        r"\.(jpg|jpeg|png|webp)(\?|$)",
                        candidate, re.I
                    )
                ):
                    image = candidate
                    break

            if not image:
                raw = field("description")
                img = BeautifulSoup(
                    raw, "html.parser"
                ).find("img")

                if img:
                    image = img.get("src", "")

            results.append({
                "title": title,
                "link": link,
                "desc": desc[:500],
                "source": name,
                "image": image,
                "time": stamp
            })

        print(name, "News:", len(results))

    except Exception as e:
        print(name, "Feed error:", type(e).__name__)

    return results

def get_news():
    results = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        for items in pool.map(
            read_feed, NEWS.items()
        ):
            results.extend(items)

    return sorted(
        results,
        key=lambda x: x["time"],
        reverse=True
    )

def get_trends():
    results = []

    for region, sources in SOURCES.items():
        for url in sources:
            try:
                response = requests.get(
                    url, headers=HEADERS, timeout=20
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

                if trends:
                    for trend in trends[:20]:
                        results.append(
                            (region, trend, url)
                        )
                    break

            except requests.RequestException:
                print("Trend source unavailable:", url)

    return results

def send_telegram(text, image=""):

    if image.startswith("https://") and len(text) <= 1024:
        try:
            response = requests.post(
                f"https://api.telegram.org/bot{TOKEN}/sendPhoto",
                json={
                    "chat_id": CHAT_ID,
                    "photo": image,
                    "caption": text
                },
                timeout=30
            )

            if response.json().get("ok"):
                return True

        except (requests.RequestException, ValueError):
            print("Photo delivery failed")

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={
                "chat_id": CHAT_ID,
                "text": text[:4096],
                "disable_web_page_preview": False
            },
            timeout=30
        )

        return response.json().get("ok", False)

    except (requests.RequestException, ValueError):
        return False

def save_history(history):
    HISTORY.write_text(
        json.dumps(history, ensure_ascii=False),
        encoding="utf-8"
    )

def post_news(history, now):

    for news in get_news():

        key = make_key(news["title"])
        link_key = make_key(news["link"])

        if key in history or link_key in history:
            continue

        text = (
            "🚨 خبر گشت | تازه‌های خبری\n\n"
            f"📰 {news['title']}\n\n"
            f"{news['desc']}\n\n"
            f"📌 منبع: {news['source']}\n"
            f"🔗 {news['link']}\n\n"
            "📡 خبر گشت"
        )

        if send_telegram(text, news["image"]):
            history[key] = now
            history[link_key] = now
            save_history(history)
            print("News published")
            return True

        raise SystemExit("Telegram delivery failed")

    return False

def post_trend(history, now):

    for region, trend, source in get_trends():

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
            f"🔗 {link}\n\n"
            f"📌 منبع: {source}\n\n"
            "📡 خبر گشت"
        )

        if send_telegram(text):
            history[key] = now
            save_history(history)
            print("Trend published")
            return True

        raise SystemExit("Telegram delivery failed")

    return False

def main():

    history = (
        json.loads(HISTORY.read_text())
        if HISTORY.exists() else {}
    )

    now = datetime.now(timezone.utc).timestamp()

    history = {
        k: v for k, v in history.items()
        if isinstance(v, (int, float))
        and now - v < 604800
    }

    slot = int(now // 600)

    if slot % 3 == 2:
        if post_trend(history, now):
            return
        if post_news(history, now):
            return
    else:
        if post_news(history, now):
            return
        if post_trend(history, now):
            return

    print("No new content available")

if __name__ == "__main__":
    main()
    
