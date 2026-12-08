import hashlib
from datetime import date, datetime

import pytest

from briefing.collector import arxiv, geeknews, github_trending, hackernews, rss
from briefing.collector.common import UTC

DAY = date(2026, 12, 7)
START = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
END = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)


class FakeResponse:
    def __init__(self, payload=None, content=b""):
        self._payload = payload
        self.content = content

    def json(self):
        return self._payload


def rss_feed(rows):
    entries = "".join(
        f"<item><title>{title}</title><link>{link}</link>"
        f"<pubDate>{published} GMT</pubDate><description>{summary}</description>"
        f"{categories}</item>"
        for title, link, published, summary, categories in rows
    )
    return f'<rss version="2.0"><channel>{entries}</channel></rss>'.encode()


def test_rss_parse_rejects_invalid_feed():
    with pytest.raises(ValueError):
        list(rss.parse(b"not a feed", DAY, "sample"))


def test_rss_parse_boundaries_kst_midnight(monkeypatch):
    feed = rss_feed([
        ("자정 직전", "https://example.org/before", "Sun, 06 Dec 2026 14:59:59", "", ""),
        ("자정", "https://example.org/start", "Sun, 06 Dec 2026 15:00:00", "", ""),
        ("자정 직전2", "https://example.org/before-end", "Mon, 07 Dec 2026 14:59:59", "", ""),
        ("다음날", "https://example.org/end", "Mon, 07 Dec 2026 15:00:00", "", ""),
    ])

    rows = list(rss.parse(feed, DAY, "sample"))

    assert [row["title"] for row in rows] == ["자정", "자정 직전2"]
    assert rows[0]["id"] == hashlib.sha1(b"rsshttps://example.org/start").hexdigest()


def test_rss_collect_continues_when_one_feed_fails(monkeypatch):
    monkeypatch.setattr(rss, "FEEDS", {
        "broken": "https://example.org/broken.xml",
        "working": "https://example.org/working.xml",
    })
    body = rss_feed([("정상 기사", "https://example.org/ok", "Mon, 07 Dec 2026 03:00:00", "", "")])

    def fake_get(url, **params):
        if url.endswith("broken.xml"):
            raise RuntimeError("boom")
        return FakeResponse(content=body)

    monkeypatch.setattr(rss, "get", fake_get)

    rows = list(rss.collect(DAY))

    assert [row["title"] for row in rows] == ["정상 기사"]
    assert rows[0]["source_detail"] == "working"


def test_hackernews_collect_merges_search_and_topstories(monkeypatch):
    start_ts = int(START.timestamp())
    end_ts = int(END.timestamp())
    search_hits = [
        {
            "objectID": "100",
            "title": "검색된 스토리",
            "url": "https://example.org/search",
            "created_at_i": start_ts,
            "author": "alice",
            "story_text": "검색 본문",
            "points": 250,
            "num_comments": 12,
        },
        {"objectID": "101", "title": "", "created_at_i": start_ts, "points": 200},
        {
            "objectID": "102",
            "title": "링크 없는 스토리",
            "created_at_i": end_ts - 1,
            "author": "bob",
            "points": 150,
        },
        {
            "objectID": "103",
            "title": "중복 스토리",
            "created_at_i": end_ts - 1,
            "points": 120,
        },
    ]
    top = {
        101: {"id": 101, "type": "story", "title": "상위 스토리", "time": end_ts - 1,
              "by": "carol", "score": 300, "descendants": 5, "url": "https://example.org/top"},
        102: {"id": 102, "type": "story", "title": "날짜 밖", "time": end_ts,
              "by": "dave", "score": 999, "descendants": 0},
        103: {"id": 103, "type": "story", "title": "중복", "time": end_ts - 1,
              "by": "eve", "score": 1, "descendants": 0},
    }

    def fake_get(url, **params):
        if url.endswith("search_by_date"):
            assert params["numericFilters"] == (
                f"created_at_i>={start_ts},created_at_i<{end_ts},points>=100")
            assert params["page"] == 0
            return FakeResponse({"hits": search_hits, "nbPages": 1})
        if url.endswith("topstories.json"):
            return FakeResponse([101, 102, 103])
        if url.endswith("/item/101.json"):
            return FakeResponse(top[101])
        raise AssertionError(f"unexpected url: {url}")

    monkeypatch.setattr(hackernews, "get", fake_get)

    rows = list(hackernews.collect(DAY))
    by_title = {row["title"]: row for row in rows}

    assert set(by_title) == {"검색된 스토리", "링크 없는 스토리", "중복 스토리", "상위 스토리"}
    assert by_title["검색된 스토리"]["url"] == "https://example.org/search"
    assert by_title["검색된 스토리"]["metrics"] == {"score": 250, "comments": 12}
    assert by_title["링크 없는 스토리"]["url"] == "https://news.ycombinator.com/item?id=102"
    assert by_title["상위 스토리"]["author"] == "carol"
    assert by_title["상위 스토리"]["metrics"] == {"score": 300, "comments": 5}
    assert by_title["상위 스토리"]["published_at"] == "2026-12-07T14:59:59Z"
    assert "날짜 밖" not in by_title
    assert "중복" not in by_title


def arxiv_xml(entries, total=None):
    def entry_xml(entry):
        categories = "".join(f'<category term="{term}" />' for term in entry["categories"])
        authors = "".join(f"<author><name>{name}</name></author>" for name in entry["authors"])
        return (
            "<entry>"
            f"<id>{entry['id']}</id>"
            f"<title>{entry['title']}</title>"
            f"<published>{entry['published']}</published>"
            f"<summary>{entry['summary']}</summary>"
            f"{authors}{categories}"
            "</entry>"
        )

    total = len(entries) if total is None else total
    return (
        '<feed xmlns="http://www.w3.org/2005/Atom" '
        'xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">'
        f"<opensearch:totalResults>{total}</opensearch:totalResults>"
        + "".join(entry_xml(entry) for entry in entries)
        + "</feed>"
    ).encode()


def test_arxiv_collect_parses_and_filters_by_kst_day(monkeypatch):
    entries = [
        {
            "id": "http://arxiv.org/abs/1", "title": "AI 시작 경계",
            "published": "2026-12-06T15:00:00Z", "summary": "  첫 줄\n 둘째 줄  ",
            "authors": ["홍길동", "Kim"], "categories": ["cs.AI", "cs.CV"],
        },
        {
            "id": "http://arxiv.org/abs/2", "title": "LG 끝 경계",
            "published": "2026-12-07T14:59:59Z", "summary": "요약",
            "authors": ["Lee"], "categories": ["cs.LG"],
        },
        {
            "id": "http://arxiv.org/abs/3", "title": "다음날",
            "published": "2026-12-07T15:00:00Z", "summary": "요약",
            "authors": ["A"], "categories": ["cs.AI"],
        },
        {
            "id": "http://arxiv.org/abs/4", "title": "다른 분야",
            "published": "2026-12-07T03:00:00Z", "summary": "요약",
            "authors": ["B"], "categories": ["cs.CV"],
        },
    ]
    calls = []

    def fake_get(url, **params):
        calls.append(params)
        return FakeResponse(content=arxiv_xml(entries))

    monkeypatch.setattr(arxiv, "get", fake_get)

    rows = list(arxiv.collect(DAY))

    assert [row["title"] for row in rows] == ["AI 시작 경계", "LG 끝 경계"]
    assert rows[0]["url"] == "https://arxiv.org/abs/1"
    assert rows[0]["author"] == "홍길동, Kim"
    assert rows[0]["raw_summary"] == "첫 줄 둘째 줄"
    assert rows[0]["source_detail"] == "cs.AI"
    assert rows[0]["tags"] == ["cs.AI", "cs.CV"]
    assert calls[0]["search_query"] == (
        "(cat:cs.AI OR cat:cs.LG OR cat:cs.CL) AND "
        "submittedDate:[202612061500 TO 202612071459]")


def test_arxiv_collect_raises_on_api_error_entry(monkeypatch):
    entries = [{
        "id": "http://arxiv.org/abs/0", "title": "Error",
        "published": "2026-12-07T03:00:00Z", "summary": "잘못된 요청",
        "authors": [], "categories": [],
    }]
    monkeypatch.setattr(arxiv, "get", lambda url, **params: FakeResponse(content=arxiv_xml(entries)))

    with pytest.raises(ValueError, match="잘못된 요청"):
        list(arxiv.collect(DAY))


def test_github_trending_collect_limits_to_daily_top_25(monkeypatch):
    rows = [
        {"repo": f"owner/repo{i}", "url": f"https://github.com/owner/repo{i}",
         "description": f"설명 {i}", "stars_total": 1000 + i, "language": "Python"}
        for i in range(30)
    ]
    snapshot = {"captured_at": "2026-12-07T03:00:00Z", "lists": {"daily": rows}}
    monkeypatch.setattr(github_trending, "get",
                        lambda url, **params: FakeResponse(snapshot))

    collected = list(github_trending.collect(DAY))

    assert len(collected) == 25
    assert collected[0]["title"] == "owner/repo0"
    assert collected[0]["author"] == "owner"
    assert collected[0]["metrics"] == {"stars": 1000}
    assert collected[0]["tags"] == ["Python"]
    assert collected[0]["published_at"] == "2026-12-07T03:00:00Z"
    assert collected[0]["id"] == hashlib.sha1(
        b"github_trendinghttps://github.com/owner/repo0").hexdigest()


def test_github_trending_rejects_snapshot_outside_day(monkeypatch):
    snapshot = {"captured_at": "2026-12-07T15:00:00Z", "lists": {"daily": []}}
    monkeypatch.setattr(github_trending, "get",
                        lambda url, **params: FakeResponse(snapshot))

    with pytest.raises(ValueError, match="outside requested KST day"):
        list(github_trending.collect(DAY))


def test_geeknews_uses_rss_parser_with_geeknews_source(monkeypatch):
    body = rss_feed([("긱뉴스 기사", "https://news.hada.io/topic?id=1",
                      "Mon, 07 Dec 2026 03:00:00", "", "")])
    monkeypatch.setattr(geeknews, "get", lambda url, **params: FakeResponse(content=body))

    rows = list(geeknews.collect(DAY))

    assert len(rows) == 1
    assert rows[0]["source"] == "geeknews"
    assert rows[0]["source_detail"] == "geeknews"
    assert rows[0]["id"] == hashlib.sha1(
        b"geeknewshttps://news.hada.io/topic?id=1").hexdigest()
