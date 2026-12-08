#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python_bin=${PYTHON_BIN:-python3}
if [[ -x .venv/bin/python && -z ${PYTHON_BIN:-} ]]; then python_bin=.venv/bin/python; fi

# GH_REPO enables fetching the hosted runner's queue before draining it.
if [[ -n ${GH_REPO:-} ]]; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  mkdir -p data/pending
  branch=$(gh repo view "$GH_REPO" --json defaultBranchRef --jq '.defaultBranchRef.name')
  gh api --method GET --paginate "repos/$GH_REPO/actions/workflows/daily.yml/runs" \
    -f branch="$branch" -f per_page=100 \
    --jq '.workflow_runs[] | select(.event == "schedule" or .event == "workflow_dispatch") | .id' > "$tmp/runs"
  gh api --paginate "repos/$GH_REPO/actions/artifacts?per_page=100" \
    --jq '.artifacts[] | select(.expired == false) | [.name, .workflow_run.id] | @tsv' > "$tmp/list"
  while read -r name run; do
    [[ $name =~ ^daily-([0-9]{4}-[0-9]{2}-[0-9]{2})-[0-9]+$ ]] || continue
    day=${BASH_REMATCH[1]}
    grep -Fxq "$run" "$tmp/runs" || continue
    [[ ! -f data/pending/$day.json ]] || continue
    if [[ -f data/synced.txt ]] && grep -Fxq "$day" data/synced.txt; then continue; fi
    gh run download "$run" -R "$GH_REPO" -n "$name" -D "$tmp/$run/$name"
    file="$tmp/$run/$name/pending/$day.json"
    if [[ -f $file ]]; then
      staged=$(mktemp data/pending/.import.XXXXXXXX)
      cp "$file" "$staged"
      mv "$staged" "data/pending/$day.json"
    fi
  done < "$tmp/list"
fi

"$python_bin" - <<'PY'
import json
from pathlib import Path

from dotenv import load_dotenv
from briefing.notifier.slack import backlog_message, send
from briefing.writers.weknora_writer import archive

load_dotenv(".env")
pending = Path("data/pending")
first = next(iter(sorted(pending.glob("*.json"))), None)
if first:
    status = archive(json.loads(first.read_text()), pending.parent)
    print(json.dumps(status, ensure_ascii=False))
    warning = backlog_message(pending)
    if warning:
        send({"text": warning})
    if status["pending_days"]:
        raise SystemExit(1)
PY
