import re
import unicodedata
from difflib import SequenceMatcher


def normalize(title):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", title).casefold()))


def score_item(item, keyword_weights):
    metrics = item["metrics"]
    base = {
        "hackernews": metrics.get("score", 0) / 10,
        "github_trending": metrics.get("stars", 0) / 100,
        "arxiv": 5, "rss": 10, "geeknews": 5,
    }[item["source"]]
    text = normalize(" ".join([item["title"], item.get("raw_summary") or "", *item.get("tags", [])]))
    matches = (weight for word, weight in keyword_weights.items()
               if re.search(r"\b" + re.escape(normalize(word)) + r"s?\b", text))
    return base * max(matches, default=1.0)


def rank_clusters(items, keyword_weights):
    ranked = sorted(({**item, "score": score_item(item, keyword_weights)} for item in items),
                    key=lambda item: -item["score"])
    titles = [normalize(item["title"]) for item in ranked]
    # Connected components preserve links through intermediate similar titles.
    parents = list(range(len(ranked)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for i, title in enumerate(titles):
        for j in range(i):
            if title and SequenceMatcher(None, titles[j], title).ratio() > 0.8:
                parents[root(i)] = root(j)

    groups = {}
    for index, item in enumerate(ranked):
        groups.setdefault(root(index), []).append(item)
    return list(groups.values())
