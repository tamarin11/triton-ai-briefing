from collections import Counter, defaultdict

from briefing.summarizer.categorizer import category_config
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


def build_payload(briefing, parent_id, regenerated=False):
    title = f"{briefing['date']} AI/Tech 브리핑"
    if regenerated:
        title += " (재생성)"
    categories = category_config()
    important, regular = briefing["important"], briefing["regular"]

    def category(item):
        name = item.get("category")
        return name if name in categories else "other"

    counts = Counter(category(item) for item in important + regular)
    top = " · ".join(f"{categories[name]['emoji']} {count}" for name, count in counts.most_common(3))
    overview = f"⭐ {len(important)}건 · 📰 {len(regular)}건 · 카테고리: {top or '없음'}"
    divider = {"object": "block", "type": "divider", "divider": {}}
    children = [block("callout", rich(overview), icon={"type": "emoji", "emoji": "💡"},
                      color="green_background"), divider, block("heading_2", rich("⭐ 하이라이트"))]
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
    children.append(block("heading_2", rich("📰 기타 소식 (카테고리별)")))
    groups = defaultdict(list)
    for item in regular:
        groups[category(item)].append(item)
    for name, items in sorted(groups.items(), key=lambda pair: -len(pair[1])):
        spec = categories[name]
        children.append(block("heading_3", rich(f"{spec['emoji']} {spec['label']} ({len(items)}건)")))
        for item in items:
            spans = rich(item["title_ko"] + " — ") + rich("원문", item["url"])
            children.append(block("bulleted_list_item", spans + rich(" · " + item["source"])))
    return {"parent": {"page_id": parent_id}, "properties": {"title": {"type": "title",
            "title": rich(title)}}, "children": children}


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
