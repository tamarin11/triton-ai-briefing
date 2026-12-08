from briefing.notifier.slack import payload, summary_first_line


def test_sections(tmp_path):
    article = dict(title_ko="제목", summary_ko="첫 문장. 다음 문장.", url="https://example.org",
                   source="rss", category="research", score=3)
    blocks = payload(dict(date="2026-12-07", important=[article]*6, regular=[]),
                     "https://example.org/page", tmp_path)["blocks"]
    assert [block["type"] for block in blocks] == ["header", "context", "divider",
                                                   *(["section"] * 5), "divider", "context"]
    assert "🧠 제목*\n첫 문장.\n" in blocks[3]["text"]["text"]
    assert summary_first_line("가"*201) == "가"*200


def test_backlog_warning_and_notion_url(tmp_path):
    import pytest

    for day in ("05", "06", "07"):
        (tmp_path / f"2026-12-{day}.json").touch()
    data = dict(date="2026-12-07", important=[], regular=[])
    blocks = payload(data, "https://example.org/page", tmp_path)["blocks"]
    assert "대기 3일치" in blocks[-1]["elements"][0]["text"]
    with pytest.raises(ValueError):
        payload(data, "http://example.org/page", tmp_path)
