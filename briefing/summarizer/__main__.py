import argparse
import json
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic

import yaml

from .openai_client import Translator
from .ranker import rank_clusters


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="input", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("data/briefing"))
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be nonnegative")
    start = monotonic()
    config = yaml.safe_load((Path(__file__).resolve().parents[2] / "config.yaml").read_text())
    raw = json.loads(args.input.read_text(encoding="utf-8"))
    day = date.fromisoformat(raw["date"]).isoformat()
    items = raw["items"][:args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    important, regular = [], []
    with closing(Translator(args.out / ".translations.sqlite3")) as translator:
        groups = rank_clusters(items, config["keyword_weights"])
        for index, (item, *duplicates) in enumerate(groups):
            selected = index < config.get("TOP_N", 5)
            entry = {key: item[key] for key in ("id", "title", "url", "source", "score")}
            entry["title_ko"], summary = translator.translate(item, selected)
            if selected:
                entry["summary_ko"] = summary
            if selected or duplicates:
                entry["duplicates"] = [{k: dup[k] for k in ("id", "source", "url")} for dup in duplicates]
            (important if selected else regular).append(entry)

    stats = dict(total_items=len(items), important=len(important), regular=len(regular), clusters=len(groups))
    output = dict(date=day, generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  important=important, regular=regular, stats=stats)
    target = args.out / f"{day}.json"
    with NamedTemporaryFile(mode="w", dir=args.out, encoding="utf-8", delete=False) as tmp:
        json.dump(output, tmp, ensure_ascii=False, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(target)
    print(f"{target} {stats} calls={translator.calls} tokens={translator.tokens} "
          f"fallbacks={translator.failures} elapsed={monotonic()-start:.2f}s")


if __name__ == "__main__":
    main()
