from datetime import date, datetime

from briefing.collector.common import KST, UTC, bounds, item, stamp


def test_bounds_maps_kst_midnight_to_utc():
    start, end = bounds(date(2026, 12, 7))
    assert start == datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
    # KST 자정 전/후 경계는 UTC 전날 15:00 을 기준으로 갈린다.
    assert start.astimezone(KST) == datetime(2026, 12, 7, 0, 0, tzinfo=KST)
    assert end.astimezone(KST) == datetime(2026, 12, 8, 0, 0, tzinfo=KST)


def test_id_is_deterministic_for_same_source_and_url():
    published = datetime(2026, 12, 7, 3, 0, tzinfo=UTC)
    first = item("rss", "openai_blog", "제목", "https://example.org/a", published)
    second = item("rss", "openai_blog", "다른 제목", "https://example.org/a", published)

    assert first["id"] == second["id"]
    assert len(first["id"]) == 40
    assert first["id"] != item("rss", "openai_blog", "제목", "https://example.org/b", published)["id"]
    assert first["id"] != item("geeknews", "openai_blog", "제목", "https://example.org/a", published)["id"]


def test_item_normalizes_title_and_optional_fields():
    published = datetime(2026, 12, 7, 3, 0, tzinfo=UTC)
    row = item("hackernews", "story", "  여러\n 공백   제목 ", "https://example.org/a",
               published, summary=None, tags=("AI",))

    assert row["title"] == "여러 공백 제목"
    assert row["raw_summary"] == ""
    assert row["metrics"] == {}
    assert row["tags"] == ["AI"]
    assert row["author"] is None
    assert row["published_at"] == "2026-12-07T03:00:00Z"
    assert row["source"] == "hackernews"
    assert row["source_detail"] == "story"


def test_stamp_always_renders_utc_with_z():
    assert stamp(datetime(2026, 12, 7, 3, 4, 5, tzinfo=KST)) == "2026-12-06T18:04:05Z"
