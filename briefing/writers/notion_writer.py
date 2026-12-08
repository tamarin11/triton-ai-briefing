from notion_client import Client
from notion_client.helpers import iterate_paginated_api


def rich(value, url=None, badge=False):
    spans = []
    for start in range(0, len(value), 1000):
        text = {"content": value[start:start + 1000]}
        if url:
            text["link"] = {"url": url}
        span = {"type": "text", "text": text}
        if badge:
            span["annotations"] = {"code": True}
        spans.append(span)
    return spans


def block(kind, spans):
    return {"object": "block", "type": kind, kind: {"rich_text": spans}}


def build_payload(briefing, parent_id, regenerated=False):
    title = f"{briefing['date']} AI/Tech 브리핑"
    if regenerated:
        title += " (재생성)"
    children = [block("heading_2", rich("하이라이트"))]
    for item in briefing["important"]:
        children.extend([
            block("heading_3", rich(item["title_ko"])),
            block("paragraph", rich(item["title"], item["url"])),
            block("paragraph", rich(item["summary_ko"])),
            block("paragraph", rich(item["source"], badge=True)),
        ])
    children.append(block("heading_2", rich("기타 소식")))
    for item in briefing["regular"]:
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
