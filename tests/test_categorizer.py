import pytest

from briefing.summarizer.categorizer import category_config, classify


@pytest.mark.parametrize("source,title,expected", [
    ("arxiv", "", "research"), ("github_trending", "", "oss"), ("rss", "outside", "other"),
    ("rss", "GPT agents MCP", "agent"), ("rss", "gPt-4", "llm"),
])
def test_classify(source, title, expected):
    assert classify(dict(title=title, source=source), category_config()) == expected
