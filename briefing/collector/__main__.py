import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import arxiv, geeknews, github_trending, hackernews, rss
from .common import KST, UTC, stamp


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", type=date.fromisoformat,
                        default=datetime.now(KST).date() - timedelta(days=1))
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    items = {}
    for module in (hackernews, arxiv, github_trending, rss, geeknews):
        name = module.__name__.split(".")[-1]
        before = len(items)
        try:
            for record in module.collect(args.date):
                items.setdefault(record["id"], record)
        except Exception as error:
            print(f"{name} failed: {error}", flush=True)
        print(f"{name}: {len(items) - before}", flush=True)
    output = {"collected_at": stamp(datetime.now(UTC)), "date": str(args.date),
              "items": list(items.values())}
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.date}.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out, delete=False) as temp:
        json.dump(output, temp, ensure_ascii=False, indent=2)
        temp.write("\n")
    Path(temp.name).replace(target)
    print(f"total: {len(items)} ({target})")
    if len(items) < 50:
        print("Warning: fewer than 50 items collected", file=sys.stderr)


if __name__ == "__main__":
    main()
