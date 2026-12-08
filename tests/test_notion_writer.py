from briefing.writers.notion_writer import build_payload


def test_translated_body_toggle_and_group_order():
    row = dict(title_ko="제목", source="rss", url="https://example.org", category="agent")
    data = dict(date="2026-12-07", important=[dict(row, summary_ko="요약", body_ko="첫째\n\n둘째")],
                regular=[row, dict(row, category="oss"), dict(row, category="oss")])
    blocks = build_payload(data, "parent")["children"]
    toggle = next(block["toggle"] for block in blocks if block["type"] == "toggle")
    assert len(toggle["children"]) == 2
    headings = [block["heading_3"]["rich_text"][0]["text"]["content"]
                for block in blocks if block["type"] == "heading_3"]
    assert headings == ["🛠️ 1. 제목", "🔓 오픈소스/릴리스 (2건)", "🛠️ 에이전트/툴 (1건)"]
