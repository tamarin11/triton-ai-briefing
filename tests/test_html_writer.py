from briefing.publishers.html_writer import build_html, build_index, write_digest, write_index


def test_build_html_contains_important_and_categories(tmp_path):
    data = {
        "date": "2026-12-09",
        "important": [{
            "id": "1", "title": "Claude 4 ships", "title_ko": "클로드 4 출시",
            "summary_ko": "요약 한 줄.", "body_ko": "전문 번역 내용",
            "url": "https://example.com/a", "source": "hackernews",
            "category": "llm", "score": 72.5,
        }],
        "regular": [{
            "id": "2", "title": "RAG paper", "title_ko": "RAG 논문",
            "url": "https://arxiv.org/x", "source": "arxiv",
            "category": "research", "score": 5.0,
        }],
    }
    html = build_html(data)
    assert "2026-12-09" in html
    assert "클로드 4 출시" in html
    assert "전문 번역 내용" in html
    assert "<details class=\"body\">" in html
    assert "cat-research" in html
    assert "RAG 논문" in html
    assert 'href="https://example.com/a"' in html


def test_build_html_escapes_html_in_title():
    data = {"date": "2026-12-09",
            "important": [{"id": "1", "title": "<script>x</script>",
                           "title_ko": "<b>해킹</b>", "summary_ko": "",
                           "url": "https://x/a", "source": "hn", "category": "security",
                           "score": 1.0}],
            "regular": []}
    html = build_html(data)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;b&gt;해킹&lt;/b&gt;" in html


def test_write_digest_and_index(tmp_path):
    data = {"date": "2026-12-09", "important": [], "regular": []}
    digest = write_digest(data, tmp_path)
    assert digest.exists() and digest.name == "2026-12-09.html"
    index = write_index(tmp_path)
    assert index.exists()
    content = index.read_text(encoding="utf-8")
    assert "2026-12-09.html" in content
    assert "📅 1일치" in content


def test_build_index_sorts_newest_first(tmp_path):
    (tmp_path / "digests").mkdir()
    for day in ["2026-12-01", "2026-12-09", "2026-12-05"]:
        (tmp_path / "digests" / f"{day}.html").write_text("x")
    html = build_index(tmp_path / "digests")
    positions = [html.find(f"{d}.html") for d in ["2026-12-09", "2026-12-05", "2026-12-01"]]
    assert positions == sorted(positions)
