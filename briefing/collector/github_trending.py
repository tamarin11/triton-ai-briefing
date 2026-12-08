from datetime import datetime

from .common import bounds, get, item


def collect(day):
    # GitHub serves only the current ranking. Use a dated snapshot of its daily list.
    base = "https://raw.githubusercontent.com/linmoxi33/github-trending-dataset/main/data"
    snapshot = get(f"{base}/{day}.json").json()
    captured = datetime.fromisoformat(snapshot["captured_at"].replace("Z", "+00:00"))
    start, end = bounds(day)
    if not start <= captured < end:
        raise ValueError("Snapshot timestamp outside requested KST day")
    for row in snapshot["lists"]["daily"][:25]:
        yield item("github_trending", "daily", row["repo"], row["url"], captured,
                   author=row["repo"].split("/")[0], summary=row.get("description"),
                   metrics={"stars": row["stars_total"]},
                   tags=[row["language"]] if row.get("language") else [])
