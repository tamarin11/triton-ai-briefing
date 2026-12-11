"""CLI: render a briefing JSON to HTML and rebuild the index.

Usage:
  python -m briefing.publishers --in data/briefing/2026-12-07.json --site-dir docs/site
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .html_writer import write_digest, write_index


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="input", type=Path, required=True)
    parser.add_argument("--site-dir", type=Path, default=Path("docs/site"))
    args = parser.parse_args(argv)

    briefing = json.loads(args.input.read_text(encoding="utf-8"))
    args.site_dir.mkdir(parents=True, exist_ok=True)

    # Keep style.css co-located with the site. Source lives in repo for editing.
    src_css = Path(__file__).resolve().parents[2] / "docs" / "site" / "style.css"
    dst_css = args.site_dir / "style.css"
    if src_css.exists() and (not dst_css.exists() or
                              dst_css.read_bytes() != src_css.read_bytes()):
        dst_css.write_bytes(src_css.read_bytes())

    digest_path = write_digest(briefing, args.site_dir)
    index_path = write_index(args.site_dir)
    print(json.dumps({
        "digest": str(digest_path),
        "index": str(index_path),
        "css": str(dst_css) if dst_css.exists() else None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
