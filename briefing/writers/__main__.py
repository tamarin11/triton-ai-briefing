import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from .notion_writer import build_payload, publish
from .weknora_writer import archive


def main(argv=None):
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="input", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    briefing = json.loads(args.input.read_text(encoding="utf-8"))
    if args.dry_run:
        payload = build_payload(briefing, os.getenv("NOTION_PARENT_PAGE_ID", "DRY_RUN_PARENT"))
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    status = archive(briefing, args.input.resolve().parent.parent)
    page_id = publish(briefing, os.environ["NOTION_PARENT_PAGE_ID"], os.environ["NOTION_TOKEN"])
    print(json.dumps({"notion_page_id": page_id, "weknora": status}, ensure_ascii=False))


if __name__ == "__main__":
    main()
