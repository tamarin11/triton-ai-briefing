import os
from datetime import date
from html import escape
from urllib.parse import urlsplit

import requests

from briefing.summarizer.categorizer import category_config


def backlog_message(pending):
    days = 0
    for path in pending.glob("*.json"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if path.is_file() and day.isoformat() == path.stem:
            days += 1
    if days >= 3:
        return f":warning: WeKnora 동기화 대기 {days}일치 — 로컬 백필 상태를 확인하세요."


def summary_first_line(summary):
    first, dot, _ = summary.strip().partition(".")
    return (first + dot)[:200]


def context(text):
    return {"type": "context", "elements": [{"type": "mrkdwn", "text": text}]}


def payload(briefing, url, pending, prefix="", digest_url=None):
    if (urlsplit(url).scheme != "https" or not urlsplit(url).hostname
            or any(c.isspace() or c in "<>|" for c in url)):
        raise ValueError("Notion HTTPS 페이지 URL을 확인하세요.")
    url = escape(url, quote=False)
    digest_link = None
    if digest_url and urlsplit(digest_url).scheme == "https" and urlsplit(digest_url).hostname \
            and not any(c.isspace() or c in "<>|" for c in digest_url):
        digest_link = escape(digest_url, quote=False)
    day = date.fromisoformat(briefing["date"])
    important = briefing["important"]
    regular = len(briefing["regular"])
    heading = f"{prefix}🤖 {day} AI/Tech 브리핑"
    header_links = f"<{url}|Notion에서 보기>"
    if digest_link:
        header_links = f"<{digest_link}|웹에서 보기> · " + header_links
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": heading}},
        context(f"⭐ {len(important)}건 · 📰 {regular}건 · " + header_links),
        {"type": "divider"},
    ]
    categories = category_config()
    for index, item in enumerate(important[:5], 1):
        title = escape(" ".join(item["title_ko"].split())[:450], quote=False)
        emoji = categories.get(item.get("category"), categories["other"])["emoji"]
        summary = escape(summary_first_line(item.get("summary_ko", "")), quote=False)
        article = item["url"]
        valid = (urlsplit(article).scheme in ("http", "https") and urlsplit(article).hostname
                 and not any(c.isspace() or c in "<>|" for c in article))
        link = escape(article, quote=False) if valid else url
        source = escape(item["source"], quote=False)
        text = (f"*{index}. {emoji} {title}*\n{summary}\n"
                f"<{link}|원문> · `{source}` · {item.get('score', 0):.1f}점")
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})
    footer = f"📋 기타 {regular}건"
    if digest_link:
        footer += f" · <{digest_link}|웹 다이제스트>"
    footer += f" · <{url}|Notion>"
    blocks.extend([{"type": "divider"}, context(footer)])
    warning = backlog_message(pending)
    if warning:
        blocks.append(context(warning))
    return {"text": heading, "blocks": blocks, "unfurl_links": False, "unfurl_media": False}


def send(message):
    try:
        response = requests.post(os.environ["SLACK_WEBHOOK_URL"], json=message,
                                 timeout=15, allow_redirects=False)
    except requests.RequestException as exc:
        raise SystemExit(f"Slack 전송 오류 ({type(exc).__name__})") from None
    if response.status_code != 200 or response.text.strip() != "ok":
        raise SystemExit(f"Slack 전송 실패 (HTTP {response.status_code})")
