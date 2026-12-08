from difflib import SequenceMatcher

import pytest

from briefing.summarizer.ranker import normalize, rank_clusters, score_item


def make_item(source, title, *, summary="", tags=(), metrics=None):
    return dict(id=f"{source}:{title}", source=source, title=title,
                url=f"https://example.org/{source}", metrics=metrics or {},
                raw_summary=summary, tags=list(tags))


# --- base_score -----------------------------------------------------------

@pytest.mark.parametrize(("source", "metrics", "base"), [
    ("hackernews", {"score": 125}, 12.5),
    ("hackernews", {"score": 0}, 0.0),
    ("hackernews", {}, 0.0),
    ("github_trending", {"stars": 250}, 2.5),
    ("github_trending", {"stars": 0}, 0.0),
    ("github_trending", {}, 0.0),
    ("arxiv", {}, 5.0),
    ("arxiv", {"score": 125, "stars": 800}, 5.0),
    ("rss", {}, 10.0),
    ("rss", {"score": 125, "stars": 800}, 10.0),
    ("geeknews", {}, 5.0),
    ("geeknews", {"score": 125, "stars": 800}, 5.0),
])
def test_base_score_per_source(source, metrics, base):
    assert score_item(make_item(source, "Storage engines", metrics=metrics), {}) == base


@pytest.mark.parametrize(("source", "metrics", "base"), [
    ("hackernews", {"score": 125}, 12.5),
    ("github_trending", {"stars": 250}, 2.5),
    ("arxiv", {}, 5.0),
    ("rss", {}, 10.0),
    ("geeknews", {}, 5.0),
])
def test_keyword_weight_above_one_multiplies_base(source, metrics, base):
    weights = {"agent": 2.0}
    item = make_item(source, "Agent pipeline", metrics=metrics)
    assert score_item(item, weights) == pytest.approx(2.0 * base)


# --- keyword_weights boundaries ------------------------------------------

@pytest.mark.parametrize(("weight", "factor"), [
    (0.0, 0.0),     # 경계: 가중치 0 은 기본값 1.0 으로 대체되지 않는다.
    (0.5, 0.5),     # 1.0 미만이면 점수를 깎는다.
    (1.0, 1.0),     # 경계: 기본값과 동일
    (1.5, 1.5),
    (2.0, 2.0),
])
def test_keyword_weight_boundary(weight, factor):
    item = make_item("rss", "Agent pipeline")
    assert score_item(item, {"agent": weight}) == pytest.approx(10.0 * factor)


def test_no_keyword_match_uses_default_one():
    item = make_item("rss", "Database internals")
    # 매칭이 없을 때만 1.0 기본값이 적용된다.
    assert score_item(item, {"agent": 2.0}) == pytest.approx(10.0)
    assert score_item(item, {}) == pytest.approx(10.0)


def test_multiple_keywords_take_max_not_sum_or_product():
    item = make_item("rss", "agent pipeline with rag")
    assert score_item(item, {"agent": 2.0, "rag": 3.0}) == pytest.approx(30.0)
    # 가장 큰 가중치 하나만 쓴다.
    assert score_item(item, {"agent": 3.0, "rag": 2.0}) == pytest.approx(30.0)


def test_keyword_matches_summary_and_tags():
    weights = {"agent": 2.0}
    assert score_item(make_item("rss", "News", summary="agent update"),
                     weights) == pytest.approx(20.0)
    assert score_item(make_item("rss", "News", tags=["agent"]),
                     weights) == pytest.approx(20.0)
    assert score_item(make_item("rss", "News", summary="no match here"),
                     weights) == pytest.approx(10.0)


@pytest.mark.parametrize(("title", "matched"), [
    ("Agent", True),          # 대소문자 무시
    ("agents", True),         # 복수형 s 허용
    ("Agents", True),
    ("agentic", False),       # 단어 경계 밖
    ("multi-agent", True),    # 정규화가 하이픈을 공백으로 바꾼다.
    ("agent 과", True),
    ("reagent", False),
])
def test_keyword_word_boundary(title, matched):
    expected = 20.0 if matched else 10.0
    assert score_item(make_item("rss", title), {"agent": 2.0}) == pytest.approx(expected)


def test_normalize_casefolds_and_strips_punctuation():
    assert normalize("  GPT-4 / RAG_based!! ") == "gpt 4 rag based"
    assert normalize("MoE") == "moe"


# --- clustering ratio boundary -------------------------------------------

# ratio > 0.8 (SequenceMatcher) 일 때만 병합된다.
def _ratio(a, b):
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def test_cluster_merges_above_ratio_boundary():
    first = "agent agents pipeline"
    second = "agent models pipeline"
    assert 0.80 < _ratio(first, second) < 0.81  # 0.8095...
    groups = rank_clusters([make_item("rss", first), make_item("rss", second)], {})
    assert len(groups) == 1
    assert {item["title"] for item in groups[0]} == {first, second}


def test_cluster_does_not_merge_at_exact_ratio_boundary():
    first = "rag x"
    second = "rag y"
    assert _ratio(first, second) == pytest.approx(0.80)
    groups = rank_clusters([make_item("rss", first), make_item("rss", second)], {})
    # ratio > 0.8 이므로 정확히 0.8 은 병합하지 않는다.
    assert len(groups) == 2


def test_cluster_does_not_merge_below_ratio_boundary():
    first = "agent agents model"
    second = "agent agents studies"
    assert 0.78 < _ratio(first, second) < 0.80  # 0.7894...
    groups = rank_clusters([make_item("rss", first), make_item("rss", second)], {})
    assert len(groups) == 2


def test_cluster_links_transitively_and_keeps_highest_score_representative():
    high = "agent agents pipeline"        # rss base 10
    middle = "agent models pipeline"      # arxiv base 5
    low = "agent models pipelines"        # geeknews base 5
    assert _ratio(high, middle) > 0.8
    assert _ratio(middle, low) > 0.8
    assert _ratio(high, low) <= 0.8       # 직접 연결은 아니지만 중간 항목으로 묶인다.

    groups = rank_clusters([make_item("rss", high),
                            make_item("arxiv", middle),
                            make_item("geeknews", low)], {})

    assert len(groups) == 1
    sources = [item["source"] for item in groups[0]]
    assert sources[0] == "rss"            # 대표는 그룹 내 최고 점수 항목
    assert sources == ["rss", "arxiv", "geeknews"]
    scores = [item["score"] for item in groups[0]]
    assert scores == sorted(scores, reverse=True)
    assert all(item["score"] <= groups[0][0]["score"] for item in groups[0])


def test_cluster_representative_uses_keyword_weighted_score():
    plain = "model evaluation study"                 # arxiv base 5, 가중치 없음
    boosted = "model evaluation studies"             # geeknews base 5, 태그 매칭
    groups = rank_clusters([make_item("arxiv", plain),
                            make_item("geeknews", boosted, tags=["rag"])], {"rag": 2.0})
    assert len(groups) == 1
    # geeknews 5 * 2 = 10 > arxiv 5 이므로 geeknews 가 대표다.
    assert groups[0][0]["source"] == "geeknews"
    assert groups[0][0]["score"] == pytest.approx(10.0)
    assert groups[0][1]["score"] == pytest.approx(5.0)
