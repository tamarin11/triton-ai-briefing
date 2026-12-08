import os
from datetime import date
from html import escape
from urllib.parse import urlsplit

import requests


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


def payload(briefing, url, pending, prefix=""):
    if (urlsplit(url).scheme != "https" or not urlsplit(url).hostname
            or any(c.isspace() or c in "<>|" for c in url)):
        raise ValueError("Notion HTTPS 페이지 URL을 확인하세요.")
    url = escape(url, quote=False)
    day = date.fromisoformat(briefing["date"])
    lines = [f"{prefix}:robot_face: *{day} AI/Tech 브리핑*", "", "*하이라이트*"]
    for index, item in enumerate(briefing["important"], 1):
        title = escape(" ".join(item["title_ko"].split()), quote=False)
        lines.append(f"{index}. {title} — <{url}|자세히>")
    lines.extend(["", f"*기타 소식 {len(briefing['regular'])}건* — <{url}|전체 보기>"])
    warning = backlog_message(pending)
    if warning:
        lines.extend(["", warning])
    return {"text": "\n".join(lines), "unfurl_links": False, "unfurl_media": False}


def send(message):
    try:
        response = requests.post(os.environ["SLACK_WEBHOOK_URL"], json=message,
                                 timeout=15, allow_redirects=False)
    except requests.RequestException as exc:
        raise SystemExit(f"Slack 전송 오류 ({type(exc).__name__})") from None
    if response.status_code != 200 or response.text.strip() != "ok":
        raise SystemExit(f"Slack 전송 실패 (HTTP {response.status_code})")
