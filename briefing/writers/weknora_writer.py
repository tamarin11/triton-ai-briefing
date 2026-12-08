import fcntl
import json
import logging
import os
from datetime import date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote, urlsplit

import requests
import yaml


def save(path, value):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        json.dump(value, tmp, ensure_ascii=False)
    Path(tmp.name).replace(path)


def ingest(session, base, kb, briefing, keywords):
    endpoint = f"{base}/api/v1/knowledge-bases/{quote(kb, safe='')}/knowledge"
    for item in briefing["important"]:
        # Include the T3 identity so an ambiguous POST timeout can be reconciled on retry.
        identity = f"{briefing['date']}/{item['id']}"
        title = f"{item['title_ko']} [{identity}]"
        response = session.get(endpoint, params={"keyword": identity, "page_size": 100}, timeout=15)
        response.raise_for_status()
        if any(row["title"] == title for row in response.json()["data"]):
            continue
        tags = list(item.get("tech_tags") or [])
        if not tags:
            tags = [word for word in keywords if word.casefold() in item["title"].casefold()]
            url = urlsplit(item["url"])
            repo = "/".join(url.path.strip("/").split("/")[:2])
            if url.hostname == "github.com" and "/" in repo:
                tags.append(repo)
        metadata = {key: item[key] for key in ("title", "summary_ko", "url")}
        metadata.update(tech_tags=tags, date=briefing["date"])
        content = yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False)
        result = session.post(endpoint + "/manual", json={
            "title": title, "status": "publish", "content": content,
            "process_config": {"graph_enabled": True},
        }, timeout=30)
        result.raise_for_status()
        if not result.json()["data"]["id"]:
            raise ValueError("WeKnora returned no knowledge ID")


def archive(briefing, data_dir):
    day = date.fromisoformat(briefing["date"])
    pending = data_dir / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    marker = data_dir / "synced.txt"
    with marker.open("a+", encoding="utf-8") as ledger, requests.Session() as session:
        fcntl.flock(ledger, fcntl.LOCK_EX)
        ledger.seek(0)
        synced = set(ledger.read().splitlines())
        current = pending / f"{day}.json"
        if str(day) not in synced and not current.exists():
            save(current, briefing)
        base = os.getenv("WEKNORA_URL", "http://localhost:8080").rstrip("/")
        try:
            session.get(base + "/health", timeout=5).raise_for_status()
            healthy = True
        except requests.RequestException as exc:
            logging.warning("WeKnora health check failed (%s)", type(exc).__name__)
            healthy = False
        outages_path = pending / ".outage-days"
        outages = set(outages_path.read_text().splitlines()) if outages_path.exists() else set()
        if healthy:
            outages.clear()
        elif str(day) not in synced:
            outages.add(str(day))
        outages_path.write_text("".join(d + "\n" for d in sorted(outages)))
        kb = os.getenv("WEKNORA_KNOWLEDGE_BASE_ID")
        key = os.getenv("WEKNORA_API_KEY")
        if key:
            session.headers["X-API-Key"] = key
        keywords = yaml.safe_load((Path(__file__).resolve().parents[2] / "config.yaml").read_text())["keyword_weights"]
        for path in sorted(pending.glob("*.json")):
            if path.stem not in synced:
                if not healthy:
                    continue
                try:
                    entry = json.loads(path.read_text())
                    if entry["date"] != path.stem:
                        raise ValueError("pending date mismatch")
                    if entry["important"] and not (kb and key):
                        raise ValueError("configure WEKNORA_KNOWLEDGE_BASE_ID and WEKNORA_API_KEY")
                    ingest(session, base, kb or "", entry, keywords)
                except (requests.RequestException, ValueError, KeyError) as exc:
                    logging.warning("WeKnora pending %s: %s", path.stem, exc)
                    continue
                ledger.write(path.stem + "\n")
                ledger.flush()
                os.fsync(ledger.fileno())
                synced.add(path.stem)
            path.unlink()
        streak = 0
        while str(day - timedelta(days=streak)) in outages:
            streak += 1
        count = len(list(pending.glob("*.json")))
        return {"healthy": healthy, "pending_days": count, "consecutive_down_days": streak,
                "alert": f"WeKnora 다운, 데이터 {count}일치 pending" if streak >= 3 else None}
