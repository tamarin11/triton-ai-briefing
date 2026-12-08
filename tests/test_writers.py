import json
from datetime import date, timedelta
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
    assert [b["type"] for b in blocks] == [
        "callout", "divider", "heading_2", "heading_3", "paragraph", "callout", "paragraph",
        "divider", "heading_2", "paragraph", "heading_3", "bulleted_list_item"]
    link = blocks[6]["paragraph"]["rich_text"][0]
    assert link["annotations"]["bold"]
    assert link["text"]["link"]["url"] == brief()["important"][0]["url"]
    assert blocks[4]["paragraph"]["rich_text"][0]["annotations"]["code"]
    assert blocks[-1]["bulleted_list_item"]["rich_text"][1]["text"]["link"] == link["text"]["link"]


def test_notion_regeneration_and_pagination(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(notion_writer, "Client", lambda auth: client)
    api = client.__enter__.return_value
    api.blocks.children.list.return_value = {"results": [{"child_page": {"title": "2026-12-01 AI/Tech 브리핑"}}],
                                             "has_more": False, "next_cursor": None}
    data = brief()
    data["important"] = [dict(data["important"][0], id=f"imp-{i}") for i in range(20)]
    data["regular"] *= 110
    api.pages.create.return_value = {"id": "page"}
    assert notion_writer.publish(data, "parent", "test") == "page"
    kwargs = api.pages.create.call_args.kwargs
    assert kwargs["properties"]["title"]["title"][0]["text"]["content"].endswith(" (재생성)")
    assert len(kwargs["children"]) == 100
    assert api.blocks.children.append.call_count >= 1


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
    assert len(json.loads(capsys.readouterr().out)["children"]) == 12


# --- Notion payload: empty sections and mixed boundaries ------------------

def test_notion_payload_without_important_items():
    data = brief()
    data["important"] = []
    payload = notion_writer.build_payload(data, "parent")
    blocks = payload["children"]
    assert [b["type"] for b in blocks] == [
        "callout", "divider", "heading_2", "heading_2", "paragraph",
        "heading_3", "bulleted_list_item"]
    assert blocks[-1]["bulleted_list_item"]["rich_text"][0]["text"]["content"] == "검색 도구 — "


def test_notion_payload_without_regular_items():
    data = brief()
    data["regular"] = []
    payload = notion_writer.build_payload(data, "parent")
    blocks = payload["children"]
    assert blocks[-2]["heading_2"]["rich_text"][0]["text"]["content"] == "📂 카테고리별 소식"
    assert blocks[-1]["type"] == "paragraph"
    assert len(blocks) == 10


def test_notion_payload_with_no_items_at_all():
    data = brief()
    data["important"] = []
    data["regular"] = []
    payload = notion_writer.build_payload(data, "parent")
    assert [b["type"] for b in payload["children"]] == [
        "callout", "divider", "heading_2", "heading_2", "paragraph"]


def publish_api(monkeypatch, results):
    client = MagicMock()
    monkeypatch.setattr(notion_writer, "Client", lambda auth: client)
    api = client.__enter__.return_value
    api.blocks.children.list.return_value = {"results": results, "has_more": False,
                                             "next_cursor": None}
    api.pages.create.return_value = {"id": "page"}
    return api


@pytest.mark.parametrize(("important_count", "initial", "appended"),
                         [(18, 97, 0), (19, 100, 2), (25, 100, 32)])
def test_notion_publish_splits_exactly_at_100(important_count, initial, appended, monkeypatch):
    api = publish_api(monkeypatch, [])
    data = brief()
    data["important"] = [dict(data["important"][0], id=f"imp-{i}") for i in range(important_count)]
    assert notion_writer.publish(data, "parent", "test") == "page"
    assert len(api.pages.create.call_args.kwargs["children"]) == initial
    if appended:
        totals = sum(len(c.kwargs["children"]) for c in api.blocks.children.append.call_args_list)
        assert totals == appended
    else:
        api.blocks.children.append.assert_not_called()


def test_notion_publish_without_same_date_page_has_no_suffix(monkeypatch):
    api = publish_api(monkeypatch, [{"type": "paragraph"},
                                    {"child_page": {"title": "2026-11-30 AI/Tech 브리핑"}}])
    notion_writer.publish(brief(), "parent", "test")
    title = api.pages.create.call_args.kwargs["properties"]["title"]["title"][0]["text"]["content"]
    assert title == "2026-12-01 AI/Tech 브리핑"


def test_notion_publish_adds_regeneration_suffix_for_same_date(monkeypatch):
    api = publish_api(monkeypatch, [
        {"child_page": {"title": "2026-11-30 AI/Tech 브리핑"}},
        {"type": "paragraph"},
        {"child_page": {"title": "2026-12-01 AI/Tech 브리핑"}},
    ])
    notion_writer.publish(brief(), "parent", "test")
    title = api.pages.create.call_args.kwargs["properties"]["title"]["title"][0]["text"]["content"]
    assert title == "2026-12-01 AI/Tech 브리핑 (재생성)"


# --- WeKnora writer: health, pending, backfill, dedup ----------------------

def install_weknora(monkeypatch):
    session = MagicMock()
    factory = MagicMock()
    factory.return_value.__enter__.return_value = session
    monkeypatch.setattr(weknora_writer.requests, "Session", factory)
    monkeypatch.setenv("WEKNORA_KNOWLEDGE_BASE_ID", "kb")
    monkeypatch.setenv("WEKNORA_API_KEY", "test")
    monkeypatch.setenv("WEKNORA_URL", "http://mock")
    created = MagicMock()
    created.json.return_value = {"data": {"id": "node"}}
    session.post.return_value = created
    return session


def weknora_route(health_status, existing=()):
    def get(url, **kwargs):
        response = MagicMock()
        response.raise_for_status.return_value = None
        if url.endswith("/health"):
            if health_status != 200:
                response.raise_for_status.side_effect = requests.HTTPError(str(health_status))
            return response
        response.json.return_value = {"data": [dict(row) for row in existing]}
        return response
    return get


def test_weknora_health_200_ingests(tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(200)
    status = weknora_writer.archive(brief(), tmp_path)
    assert status == {"healthy": True, "pending_days": 0,
                      "consecutive_down_days": 0, "alert": None}
    assert session.post.call_count == 1
    assert session.post.call_args.args == (
        "http://mock/api/v1/knowledge-bases/kb/knowledge/manual",)
    assert (tmp_path / "synced.txt").read_text().splitlines() == ["2026-12-01"]
    assert not list((tmp_path / "pending").glob("*.json"))


def test_weknora_health_503_queues_pending(tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(503)
    data = brief()
    status = weknora_writer.archive(data, tmp_path)
    assert status == {"healthy": False, "pending_days": 1,
                      "consecutive_down_days": 1, "alert": None}
    pending = tmp_path / "pending" / "2026-12-01.json"
    assert json.loads(pending.read_text()) == data
    assert session.post.call_count == 0
    assert (tmp_path / "synced.txt").read_text() == ""


def test_weknora_backfills_after_recovery(tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(503)
    for day in ("2026-12-01", "2026-12-02"):
        status = weknora_writer.archive(brief(day), tmp_path)
        assert status["healthy"] is False
    assert status["consecutive_down_days"] == 2
    assert status["pending_days"] == 2

    session.get.side_effect = weknora_route(200)
    status = weknora_writer.archive(brief("2026-12-02"), tmp_path)
    assert status == {"healthy": True, "pending_days": 0,
                      "consecutive_down_days": 0, "alert": None}
    assert session.post.call_count == 2
    assert (tmp_path / "synced.txt").read_text().splitlines() == ["2026-12-01", "2026-12-02"]
    assert not list((tmp_path / "pending").glob("*.json"))


def test_weknora_same_date_pending_is_not_duplicated_or_overwritten(tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(503)
    first = brief()
    weknora_writer.archive(first, tmp_path)

    changed = brief()
    changed["important"][0]["title_ko"] = "바뀐 제목"
    status = weknora_writer.archive(changed, tmp_path)

    files = list((tmp_path / "pending").glob("*.json"))
    assert [path.name for path in files] == ["2026-12-01.json"]
    assert json.loads(files[0].read_text()) == first
    assert status["pending_days"] == 1
    assert status["consecutive_down_days"] == 1


def test_weknora_already_synced_date_is_not_reingested(tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(200)
    weknora_writer.archive(brief(), tmp_path)

    changed = brief()
    changed["important"][0]["title_ko"] = "바뀐 제목"
    status = weknora_writer.archive(changed, tmp_path)

    assert status["pending_days"] == 0
    assert session.post.call_count == 1
    assert (tmp_path / "synced.txt").read_text().splitlines() == ["2026-12-01"]
    assert not list((tmp_path / "pending").glob("*.json"))


def test_weknora_skips_post_when_same_title_exists(tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(
        200, existing=[{"title": "검색 도구 [2026-12-01/42]"}])
    status = weknora_writer.archive(brief(), tmp_path)
    assert session.post.call_count == 0
    assert status["pending_days"] == 0
    assert (tmp_path / "synced.txt").read_text().splitlines() == ["2026-12-01"]


@pytest.mark.parametrize("days", [1, 2, 3, 4, 5])
def test_weknora_consecutive_down_days_return_value(days, tmp_path, monkeypatch):
    session = install_weknora(monkeypatch)
    session.get.side_effect = weknora_route(503)
    for offset in range(days):
        day = (date(2026, 12, 1) + timedelta(days=offset)).isoformat()
        status = weknora_writer.archive(brief(day), tmp_path)
        assert status["healthy"] is False
        assert status["pending_days"] == offset + 1
        assert status["consecutive_down_days"] == offset + 1
        if offset + 1 >= 3:
            assert status["alert"] == f"WeKnora 다운, 데이터 {offset + 1}일치 pending"
        else:
            assert status["alert"] is None
        assert set(status) == {"healthy", "pending_days", "consecutive_down_days", "alert"}
