import json
from datetime import datetime

from briefing.collector import arxiv, geeknews, github_trending, hackernews, rss
from briefing.collector.common import UTC, item


def make_item(source, slug):
    return item(source, "detail", f"{source} 기사", f"https://example.org/{slug}",
                datetime(2026, 12, 7, 3, 0, tzinfo=UTC))


def test_main_isolates_failing_source(monkeypatch, tmp_path, capsys):
    from briefing.collector.__main__ import main

    monkeypatch.setattr(hackernews, "collect", lambda day: [make_item("hackernews", "hn")])
    monkeypatch.setattr(github_trending, "collect", lambda day: [make_item("github_trending", "gh")])
    monkeypatch.setattr(rss, "collect", lambda day: [make_item("rss", "rss")])
    monkeypatch.setattr(geeknews, "collect", lambda day: [make_item("geeknews", "gn")])

    def broken(day):
        raise RuntimeError("boom")

    monkeypatch.setattr(arxiv, "collect", broken)
    monkeypatch.setattr("sys.argv", ["collector", "--date", "2026-12-07",
                                     "--out", str(tmp_path)])

    main()  # 예외가 밖으로 새지 않아야 한다.

    output = json.loads((tmp_path / "2026-12-07.json").read_text(encoding="utf-8"))
    assert output["date"] == "2026-12-07"
    assert {row["source"] for row in output["items"]} == {
        "hackernews", "github_trending", "rss", "geeknews"}
    assert "arxiv failed: boom" in capsys.readouterr().out


def test_main_keeps_items_yielded_before_a_source_raises(monkeypatch, tmp_path):
    from briefing.collector.__main__ import main

    def partial(day):
        yield make_item("hackernews", "kept")
        raise RuntimeError("mid-stream")

    monkeypatch.setattr(hackernews, "collect", partial)
    monkeypatch.setattr(arxiv, "collect", lambda day: [make_item("arxiv", "ax")])
    monkeypatch.setattr(github_trending, "collect", lambda day: [])
    monkeypatch.setattr(rss, "collect", lambda day: [])
    monkeypatch.setattr(geeknews, "collect", lambda day: [])
    monkeypatch.setattr("sys.argv", ["collector", "--date", "2026-12-07",
                                     "--out", str(tmp_path)])

    main()

    output = json.loads((tmp_path / "2026-12-07.json").read_text(encoding="utf-8"))
    assert [row["source"] for row in output["items"]] == ["hackernews", "arxiv"]
