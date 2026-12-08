import pytest

from briefing.summarizer.ranker import rank_clusters, score_item


def item(source, title):
    return dict(source=source, title=title, metrics={"score": 120, "stars": 800})


@pytest.mark.parametrize(("source", "base"), [
    ("hackernews", 12), ("arxiv", 5), ("github_trending", 8), ("rss", 10), ("geeknews", 5),
])
def test_scores(source, base):
    weights = {"RAG": 2, "GPT": 2}
    assert score_item(item(source, "Storage engines"), weights) == base
    assert score_item(item(source, "GPT-4 with rag"), weights) == 2 * base


def test_clusters():
    groups = rank_clusters([item("arxiv", "Agent: evaluation study"),
                            item("rss", "AGENT evaluation studies"),
                            item("geeknews", "Database internals")], {})
    assert [[i["source"] for i in group] for group in groups] == [["rss", "arxiv"], ["geeknews"]]
