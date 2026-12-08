import calendar
from datetime import datetime

import feedparser
from bs4 import BeautifulSoup

from .common import UTC, bounds, get, item

FEEDS = {
    "anthropic_blog": "https://www.anthropic.com/news/rss.xml",
    "openai_blog": "https://openai.com/blog/rss.xml",
    "deepmind_blog": "https://deepmind.google/blog/rss.xml",
    "google_research": "https://research.google/blog/rss/",
    "meta_ai": "https://ai.meta.com/blog/rss/",
}


def parse(data, day, detail, source="rss"):
    feed = feedparser.parse(data)
    if not feed.version or (feed.bozo and not feed.entries):
        raise ValueError("Invalid feed")
    start, end = bounds(day)
    for entry in feed.entries:
        parts = entry.get("published_parsed") or entry.get("updated_parsed")
        if not parts or not entry.get("link") or not entry.get("title"):
            continue
        published = datetime.fromtimestamp(calendar.timegm(parts), UTC)
        if start <= published < end:
            yield item(source, detail, entry.title, entry.link, published,
                       author=entry.get("author"),
                       summary=BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True),
                       tags=[tag.term for tag in entry.get("tags", []) if tag.get("term")])


def collect(day):
    for detail, url in FEEDS.items():
        try:
            yield from parse(get(url).content, day, detail)
        except Exception as error:
            print(f"{detail} failed: {error}", flush=True)
