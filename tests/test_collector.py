from datetime import date
from hashlib import sha1

from briefing.collector.rss import parse


def test_rss_filters_kst_day_and_normalizes_items():
    entries = "".join(
        f"<item><title>기사 {i}</title><link>https://example.org/{i}</link>"
        f"<pubDate>{timestamp} GMT</pubDate><description>&lt;b&gt;요약&lt;/b&gt;</description>"
        "<category>AI</category></item>"
        for i, timestamp in enumerate(["Sun, 06 Dec 2026 14:59:59", "Sun, 06 Dec 2026 15:00:00",
                                       "Mon, 07 Dec 2026 14:59:59", "Mon, 07 Dec 2026 15:00:00"])
    )
    feed = f'<rss version="2.0"><channel>{entries}</channel></rss>'
    rows = list(parse(feed.encode(), date(2026, 12, 7), "sample"))
    assert [row["title"] for row in rows] == ["기사 1", "기사 2"]
    assert rows[0]["id"] == sha1(b"rsshttps://example.org/1").hexdigest()
    assert rows[0]["published_at"] == "2026-12-06T15:00:00Z"
    assert rows[0]["tags"] == ["AI"]
    assert rows[0]["raw_summary"] == "요약"
