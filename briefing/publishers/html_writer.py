"""Render a daily briefing as a standalone HTML digest (TLDR-style)."""
from __future__ import annotations

import html
from collections import Counter, defaultdict
from pathlib import Path

from briefing.summarizer.categorizer import category_config, full_config


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def _attr(url: str) -> str:
    return html.escape(url or "", quote=True)


def _category(item, categories):
    name = item.get("category")
    return name if name in categories else "other"


def _chip(label: str) -> str:
    return f'<span class="chip">{_esc(label)}</span>'


def _highlight_block(idx, item, categories):
    cat = _category(item, categories)
    spec = categories[cat]
    cat_label = f'{spec["emoji"]} {spec["label"]}'
    summary = _esc(item.get("summary_ko") or item.get("raw_summary") or "")
    url = _attr(item["url"])
    title_ko = _esc(item.get("title_ko") or item["title"])
    title_orig = _esc(item["title"])
    source = _esc(item.get("source", ""))
    score = item.get("score", 0)

    parts = [f'<article class="highlight" id="highlight-{idx}">']
    parts.append(f'  <h3><a href="{url}" target="_blank" rel="noopener">{idx}. {title_ko}</a></h3>')
    parts.append('  <div class="meta">')
    parts.append(f'    <span class="tag">{_esc(cat_label)}</span>')
    parts.append(f'    <span>{source}</span>')
    parts.append(f'    <span>· {score:.1f}점</span>')
    parts.append('  </div>')
    if summary:
        parts.append(f'  <p class="summary">{summary}</p>')
    parts.append('  <div class="links">')
    parts.append(f'    <a href="{url}" target="_blank" rel="noopener">원문 보기 →</a>')
    parts.append(f'    <span style="color: var(--muted); font-size: 13px;">원제: {title_orig}</span>')
    parts.append('  </div>')
    body_ko = (item.get("body_ko") or "").strip()
    if body_ko:
        body_html = _esc(body_ko)
        parts.append('  <details class="body">')
        parts.append('    <summary>한글 전문 보기</summary>')
        parts.append(f'    <div class="content">{body_html}</div>')
        parts.append('  </details>')
    parts.append('</article>')
    return "\n".join(parts)


def _category_list(items, limit):
    preview = items[:limit]
    rest = items[limit:]
    rows = []
    for item in preview:
        title = _esc(item.get("title_ko") or item["title"])
        url = _attr(item["url"])
        source = _esc(item.get("source", ""))
        score = item.get("score", 0)
        rows.append(
            f'<li><a href="{url}" target="_blank" rel="noopener">{title}</a>'
            f'<span class="inline-meta">{source} · {score:.1f}점</span></li>'
        )
    html_out = "<ul>\n" + "\n".join(rows) + "\n</ul>"
    if rest:
        rest_rows = []
        for item in rest:
            title = _esc(item.get("title_ko") or item["title"])
            url = _attr(item["url"])
            source = _esc(item.get("source", ""))
            rest_rows.append(
                f'<li><a href="{url}" target="_blank" rel="noopener">{title}</a>'
                f'<span class="inline-meta">{source}</span></li>'
            )
        html_out += (
            f'\n<details class="rest"><summary>나머지 {len(rest)}건 보기</summary>\n'
            '<ul>\n' + "\n".join(rest_rows) + "\n</ul>\n</details>"
        )
    return html_out


def build_html(briefing: dict, css_href: str = "../style.css") -> str:
    """Render a single daily briefing to standalone HTML."""
    categories = category_config()
    top_n = full_config().get("category_top_n", 10)
    date = briefing["date"]
    important = briefing.get("important") or []
    regular = briefing.get("regular") or []
    all_items = important + regular

    counts = Counter(_category(it, categories) for it in all_items)
    stat_chips = "".join(
        f'<span class="chip">{categories[name]["emoji"]} {categories[name]["label"]} {count}</span>'
        for name, count in counts.most_common()
    )

    # Jump nav
    jump_links = ['<a href="#highlights">⭐ 하이라이트</a>']
    for name, _ in counts.most_common():
        if name == "other" and counts[name] == 0:
            continue
        spec = categories[name]
        regs_in_cat = sum(1 for it in regular if _category(it, categories) == name)
        if regs_in_cat == 0:
            continue
        jump_links.append(f'<a href="#cat-{name}">{spec["emoji"]} {spec["label"]}</a>')

    # Highlights
    highlights_html = "\n".join(
        _highlight_block(i, item, categories) for i, item in enumerate(important, 1)
    )

    # Category sections (regular only, sorted by count desc)
    groups = defaultdict(list)
    for item in regular:
        groups[_category(item, categories)].append(item)
    for name in groups:
        groups[name].sort(key=lambda it: -it.get("score", 0))

    category_sections = []
    for name, items in sorted(groups.items(), key=lambda p: -len(p[1])):
        spec = categories[name]
        heading = f'{spec["emoji"]} {spec["label"]}'
        category_sections.append(
            f'<div class="category" id="cat-{name}">\n'
            f'  <h3>{_esc(heading)}<span class="count">· {len(items)}건</span></h3>\n'
            f'  {_category_list(items, top_n)}\n'
            '</div>'
        )
    category_html = "\n".join(category_sections) or '<p style="color:var(--muted)">기타 소식 없음</p>'

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(date)} AI/Tech 브리핑</title>
<link rel="stylesheet" href="{_attr(css_href)}">
</head>
<body>
<div class="container">
<header class="hero">
  <p class="brand">AI/Tech Daily Briefing</p>
  <h1>{_esc(date)}</h1>
  <div class="stats">
    <span class="chip">⭐ 하이라이트 {len(important)}</span>
    <span class="chip">📰 기타 {len(regular)}</span>
    {stat_chips}
  </div>
  <nav class="jump">
    {" ".join(jump_links)}
  </nav>
</header>

<section id="highlights">
  <h2>⭐ 하이라이트 <span class="count">상위 {len(important)}건</span></h2>
  {highlights_html or '<p style="color:var(--muted)">오늘의 하이라이트가 없습니다.</p>'}
</section>

<section id="categories">
  <h2>📂 카테고리별 소식 <span class="count">각 상위 {top_n}건 · 전체 {len(regular)}건</span></h2>
  {category_html}
</section>

<footer>
  <p>Generated by <a href="https://github.com/tamarin11/triton-ai-briefing">triton-ai-briefing</a> · <a href="../index.html">전체 날짜 보기</a></p>
</footer>
</div>
</body>
</html>
"""


def write_digest(briefing: dict, out_dir: Path) -> Path:
    """Write <out_dir>/digests/<date>.html and return its path."""
    out_dir = Path(out_dir)
    digests = out_dir / "digests"
    digests.mkdir(parents=True, exist_ok=True)
    path = digests / f"{briefing['date']}.html"
    path.write_text(build_html(briefing, css_href="../style.css"), encoding="utf-8")
    return path


def build_index(digests_dir: Path) -> str:
    """Scan digests dir and build an index page listing all dates (newest first)."""
    digests_dir = Path(digests_dir)
    files = sorted(digests_dir.glob("*.html"), reverse=True)
    rows = []
    for f in files:
        date = f.stem
        rows.append(
            f'<li><a href="digests/{_attr(f.name)}">{_esc(date)} 브리핑</a></li>'
        )
    body = "\n".join(rows) or '<li style="color:var(--muted)">아직 발행된 브리핑이 없습니다.</li>'
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI/Tech Daily Briefing</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<div class="container">
<header class="hero">
  <p class="brand">AI/Tech Daily Briefing</p>
  <h1>아카이브</h1>
  <div class="stats">
    <span class="chip">📅 {len(files)}일치</span>
  </div>
</header>
<ul class="index-list">
{body}
</ul>
<footer>
  <p>Generated by <a href="https://github.com/tamarin11/triton-ai-briefing">triton-ai-briefing</a></p>
</footer>
</div>
</body>
</html>
"""


def write_index(out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    digests = out_dir / "digests"
    digests.mkdir(parents=True, exist_ok=True)
    path = out_dir / "index.html"
    path.write_text(build_index(digests), encoding="utf-8")
    return path
