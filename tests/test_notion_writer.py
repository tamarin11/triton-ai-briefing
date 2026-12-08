from briefing.writers.notion_writer import build_payload
from briefing.summarizer.categorizer import full_config


def test_translated_body_toggle_and_group_order():
    row = dict(title_ko="제목", source="rss", url="https://example.org", category="agent", score=5)
    data = dict(date="2026-12-07",
                important=[dict(row, summary_ko="요약", body_ko="첫째\n\n둘째")],
                regular=[row, dict(row, category="oss"), dict(row, category="oss")])
    blocks = build_payload(data, "parent")["children"]
    toggle = next(b["toggle"] for b in blocks if b["type"] == "toggle"
                  and b["toggle"]["rich_text"][0]["text"]["content"] == "📖 한글 전문 보기")
    assert len(toggle["children"]) == 2
    headings = [b["heading_3"]["rich_text"][0]["text"]["content"]
                for b in blocks if b["type"] == "heading_3"]
    assert headings == ["🛠️ 1. 제목", "🔓 오픈소스/릴리스 (2건)", "🛠️ 에이전트/툴 (1건)"]


def test_category_preview_and_rest_toggle():
    full_config.cache_clear()
    top_n = full_config().get("category_top_n", 10)
    items = [dict(title_ko=f"T{i}", source="hackernews", url=f"https://x/{i}",
                  category="llm", score=float(100 - i)) for i in range(top_n + 3)]
    data = dict(date="2026-12-09", important=[], regular=items)
    blocks = build_payload(data, "parent")["children"]
    bullets = [b for b in blocks if b["type"] == "bulleted_list_item"]
    rest_toggle = next((b for b in blocks if b["type"] == "toggle"
                        and "나머지" in b["toggle"]["rich_text"][0]["text"]["content"]), None)
    assert len(bullets) == top_n
    assert rest_toggle is not None
    assert len(rest_toggle["toggle"]["children"]) == 3
    titles = [b["bulleted_list_item"]["rich_text"][0]["text"]["content"] for b in bullets]
    assert titles[0].startswith("T0 ")


def test_category_no_rest_when_small():
    data = dict(date="2026-12-09", important=[],
                regular=[dict(title_ko="A", source="rss", url="https://a", category="agent", score=1)])
    blocks = build_payload(data, "parent")["children"]
    assert not any(b["type"] == "toggle"
                   and "나머지" in b["toggle"]["rich_text"][0]["text"]["content"]
                   for b in blocks)
