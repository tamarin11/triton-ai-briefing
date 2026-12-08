import json
from unittest.mock import MagicMock

import pytest
import requests

from briefing.writers import notion_writer, weknora_writer
from briefing.writers.__main__ import main


def brief(day="2026-12-01"):
    item = dict(id="42", title="RAG toolkit", title_ko="검색 도구", summary_ko="요약",
                url="https://github.com/example/tool", source="github_trending")
    return {"date": day, "important": [item], "regular": [dict(item, id="43")]}


def test_notion_payload():
    payload = notion_writer.build_payload(brief(), "parent")
    assert payload["properties"]["title"]["title"][0]["text"]["content"] == "2026-12-01 AI/Tech 브리핑"
    blocks = payload["children"]
    assert [b["type"] for b in blocks] == ["heading_2", "heading_3", "paragraph", "paragraph",
                                          "paragraph", "heading_2", "bulleted_list_item"]
    original = blocks[2]["paragraph"]["rich_text"][0]["text"]
    assert original == {"content": "RAG toolkit", "link": {"url": brief()["important"][0]["url"]}}
    assert blocks[4]["paragraph"]["rich_text"][0]["annotations"]["code"]
    assert blocks[-1]["bulleted_list_item"]["rich_text"][1]["text"]["link"] == original["link"]


def test_notion_regeneration_and_pagination(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(notion_writer, "Client", lambda auth: client)
    api = client.__enter__.return_value
    api.blocks.children.list.return_value = {"results": [{"child_page": {"title": "2026-12-01 AI/Tech 브리핑"}}],
                                             "has_more": False, "next_cursor": None}
    data = brief()
    data["regular"] *= 110
    api.pages.create.return_value = {"id": "page"}
    assert notion_writer.publish(data, "parent", "test") == "page"
    kwargs = api.pages.create.call_args.kwargs
    assert kwargs["properties"]["title"]["title"][0]["text"]["content"].endswith(" (재생성)")
    assert len(kwargs["children"]) == 100
    assert len(api.blocks.children.append.call_args.kwargs["children"]) == 16


def test_queue_backfill_and_dedup(tmp_path, monkeypatch):
    session = MagicMock()
    mock = MagicMock()
    mock.return_value.__enter__.return_value = session
    monkeypatch.setattr(weknora_writer.requests, "Session", mock)
    monkeypatch.setenv("WEKNORA_KNOWLEDGE_BASE_ID", "kb")
    monkeypatch.setenv("WEKNORA_API_KEY", "test")
    monkeypatch.setenv("WEKNORA_URL", "http://mock")
    session.get.side_effect = requests.ConnectionError()
    for day in range(1, 4):
        data = brief(f"2026-12-0{day}")
        status = weknora_writer.archive(data, tmp_path)
        assert status["consecutive_down_days"] == day
        assert bool(status["alert"]) == (day == 3)
    assert len(list((tmp_path / "pending").glob("*.json"))) == 3
    session.get.side_effect = None
    session.get.return_value.json.return_value = {"data": []}
    session.post.return_value.json.return_value = {"data": {"id": "node"}}
    status = weknora_writer.archive(data, tmp_path)
    assert status["pending_days"] == 0
    assert session.post.call_count == 3
    assert session.post.call_args.args == ("http://mock/api/v1/knowledge-bases/kb/knowledge/manual",)
    assert "example/tool" in session.post.call_args.kwargs["json"]["content"]
    weknora_writer.archive(data, tmp_path)
    assert session.post.call_count == 3
    assert (tmp_path / "synced.txt").read_text().splitlines() == [f"2026-12-0{i}" for i in range(1, 4)]


def test_dry_run(tmp_path, monkeypatch, capsys):
    path = tmp_path / "input.json"
    path.write_text(json.dumps(brief()))
    monkeypatch.setattr("briefing.writers.__main__.load_dotenv", lambda path: None)
    monkeypatch.setattr("briefing.writers.__main__.archive", lambda *args: pytest.fail("archive called"))
    monkeypatch.setattr("briefing.writers.__main__.publish", lambda *args: pytest.fail("publish called"))
    main(["--in", str(path), "--dry-run"])
    assert len(json.loads(capsys.readouterr().out)["children"]) == 7
