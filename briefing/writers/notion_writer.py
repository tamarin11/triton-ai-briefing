from collections import Counter, defaultdict

from briefing.summarizer.categorizer import category_config, full_config
from notion_client import Client
from notion_client.helpers import iterate_paginated_api


def rich(value, url=None, **annotations):
    spans = []
    for start in range(0, len(value), 1000):
        text = {"content": value[start:start + 1000]}
        if url:
            text["link"] = {"url": url}
        span = {"type": "text", "text": text}
        if annotations:
            span["annotations"] = annotations
        spans.append(span)
    return spans


def block(kind, spans, **properties):
    return {"object": "block", "type": kind, kind: {"rich_text": spans, **properties}}


def _regular_bullet(item, show_score=True):
    spans = rich(f"{item['title_ko']} — ") + rich("원문", item["url"], color="blue")
    tail = f" · {item['source']}"
    if show_score:
        tail += f" · {item.get('score', 0):.1f}점"
    spans += rich(tail, color="gray")
    return block("bulleted_list_item", spans)


def build_payload(briefing, parent_id, regenerated=False):
    title = f"{briefing['date']} AI/Tech 브리핑"
    if regenerated:
        title += " (재생성)"
    categories = category_config()
    top_n = full_config().get("category_top_n", 10)
    important, regular = briefing["important"], briefing["regular"]

    def category(item):
        name = item.get("category")
        return name if name in categories else "other"

    counts = Counter(category(item) for item in important + regular)
    top = " · ".join(f"{categories[name]['emoji']} {count}"
                    for name, count in counts.most_common(3))
    overview = f"⭐ {len(important)}건 · 📰 {len(regular)}건 · 카테고리: {top or '없음'}"
    divider = {"object": "block", "type": "divider", "divider": {}}

    children = [
        block("callout", rich(overview),
              icon={"type": "emoji", "emoji": "💡"}, color="green_background"),
        divider,
        block("heading_2", rich("⭐ 하이라이트")),
    ]
    for index, item in enumerate(important, 1):
        spec = categories[category(item)]
        metadata = (rich(f"[{item['source']}]", code=True)
                    + rich(f" · {item.get('score', 0):.1f}점 · ", color="gray")
                    + rich(spec["label"], color="blue_background"))
        children.extend([
            block("heading_3", rich(f"{spec['emoji']} {index}. {item['title_ko']}")),
            block("paragraph", metadata),
            block("callout", rich(item["summary_ko"]), icon={"type": "emoji", "emoji": "💬"},
                  color="blue_background"),
            block("paragraph", rich("🔗 원문 보기 →", item["url"], bold=True)),
        ])
        if body := item.get("body_ko", "").strip():
            parts = [part for part in body.split("\n\n") if part.strip()]
            paragraphs = [block("paragraph", rich(part)) for part in parts[:99]]
            if len(parts) > 99:
                paragraphs.append(block("paragraph", rich("\n\n".join(parts[99:]))))
            children.append(block("toggle", rich("📖 한글 전문 보기"), children=paragraphs))
        children.append(divider)

    children.append(block("heading_2", rich("📂 카테고리별 소식")))
    children.append(block("paragraph",
        rich(f"각 카테고리 상위 {top_n}건을 먼저 보여주고, 나머지는 토글로 접었습니다. 점수순 정렬.",
             color="gray", italic=True)))

    groups = defaultdict(list)
    for item in regular:
        groups[category(item)].append(item)
    for name, items in sorted(groups.items(), key=lambda pair: -len(pair[1])):
        spec = categories[name]
        items_sorted = sorted(items, key=lambda it: -it.get("score", 0))
        preview = items_sorted[:top_n]
        rest = items_sorted[top_n:]
        children.append(block("heading_3",
            rich(f"{spec['emoji']} {spec['label']} ({len(items)}건)")))
        for item in preview:
            children.append(_regular_bullet(item))
        if rest:
            rest_blocks = [_regular_bullet(item, show_score=False) for item in rest[:99]]
            if len(rest) > 99:
                rest_blocks.append(block("paragraph",
                    rich(f"…외 {len(rest) - 99}건 (Notion 블록 한도로 생략)", color="gray")))
            children.append(block("toggle",
                rich(f"📁 나머지 {len(rest)}건 보기", bold=True),
                children=rest_blocks))

    return {"parent": {"page_id": parent_id},
            "properties": {"title": {"type": "title", "title": rich(title)}},
            "children": children}


def publish(briefing, parent_id, token):
    with Client(auth=token) as client:
        title = f"{briefing['date']} AI/Tech 브리핑"
        existing = iterate_paginated_api(client.blocks.children.list, block_id=parent_id)
        duplicate = any(b.get("child_page", {}).get("title") == title for b in existing)
        payload = build_payload(briefing, parent_id, duplicate)
        children = payload.pop("children")
        page = client.pages.create(**payload, children=children[:100])
        for start in range(100, len(children), 100):
            client.blocks.children.append(block_id=page["id"], children=children[start:start + 100])
        return page["id"]
