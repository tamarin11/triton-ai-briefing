from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .common import UTC, bounds, get, item

API = "https://hacker-news.firebaseio.com/v0"


def story(story_id):
    return get(f"{API}/item/{story_id}.json").json()


def collect(day):
    start, end = bounds(day)
    seen = set()
    # Firebase has no date lookup. HN's search index supplies older 100-point stories.
    filters = f"created_at_i>={int(start.timestamp())},created_at_i<{int(end.timestamp())},points>=100"
    page = 0
    try:
        while True:
            result = get("https://hn.algolia.com/api/v1/search_by_date", tags="story",
                         numericFilters=filters, hitsPerPage=100, page=page).json()
            for hit in result["hits"]:
                story_id = hit["objectID"]
                if not hit.get("title"):
                    continue
                seen.add(story_id)
                yield item("hackernews", "story", hit["title"],
                           hit.get("url") or f"https://news.ycombinator.com/item?id={story_id}",
                           datetime.fromtimestamp(hit["created_at_i"], UTC), author=hit.get("author"),
                           summary=hit.get("story_text"),
                           metrics={"score": hit["points"], "comments": hit.get("num_comments") or 0})
            page += 1
            if page >= result["nbPages"]:
                break
    except Exception as error:
        print(f"Hacker News search failed: {error}", flush=True)

    ids = get(f"{API}/topstories.json").json()[:50]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for future in [pool.submit(story, i) for i in ids if str(i) not in seen]:
            try:
                row = future.result()
            except Exception as error:
                print(f"Hacker News item failed: {error}", flush=True)
                continue
            if not row or not row.get("title") or row.get("type") != "story":
                continue
            published = datetime.fromtimestamp(row["time"], UTC)
            if start <= published < end:
                yield item("hackernews", "story", row["title"],
                           row.get("url") or f"https://news.ycombinator.com/item?id={row['id']}",
                           published, author=row.get("by"), summary=row.get("text"),
                           metrics={"score": row.get("score", 0), "comments": row.get("descendants", 0)})
