import re
from functools import lru_cache
from pathlib import Path

import yaml


@lru_cache(maxsize=1)
def full_config():
    path = Path(__file__).resolve().parents[2] / "config.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def category_config():
    return full_config()["categories"]


def classify(item, categories) -> str:
    fields = [item["title"], item.get("raw_summary") or "", *(item.get("tags") or [])]
    text = "\n".join(fields)
    scores = {
        name: sum(len(re.findall(r"(?<![a-z0-9])" + re.escape(keyword) + r"s?(?![a-z])",
                                 text, re.I)) for keyword in spec["keywords"])
        for name, spec in categories.items()
    }
    if any(scores.values()):
        return max(scores, key=scores.get)
    return {"arxiv": "research", "github_trending": "oss"}.get(item.get("source"), "other")
