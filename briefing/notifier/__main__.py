import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from .slack import payload, send


def main():
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--briefing", required=True, type=Path)
    parser.add_argument("--notion-url", required=True)
    parser.add_argument("--digest-url", default=None, help="GH Pages HTML digest URL")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test", action="store_true", help="prefix with [TEST] T5 smoke")
    args = parser.parse_args()
    briefing = json.loads(args.briefing.read_text(encoding="utf-8"))
    message = payload(briefing, args.notion_url, args.briefing.resolve().parents[1] / "pending",
                      "[TEST] T5 smoke " if args.test else "",
                      digest_url=args.digest_url)
    if args.dry_run:
        print(json.dumps(message, ensure_ascii=False))
    else:
        send(message)


if __name__ == "__main__":
    main()
