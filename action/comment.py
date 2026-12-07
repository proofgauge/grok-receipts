"""Optional pull-request comment. Uses GITHUB_TOKEN only. No other secrets."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Import render_summary from the sibling runner without installing a package.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import render_summary  # noqa: E402


def main() -> int:
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        print("comment_on_pr is set, but this run is not a pull_request event; skipping")
        return 0
    token = os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        print("comment_on_pr requires github_token (default: github.token)", file=sys.stderr)
        return 2
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not event_path or not repo:
        print("missing GITHUB_EVENT_PATH or GITHUB_REPOSITORY", file=sys.stderr)
        return 2
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    number = (event.get("pull_request") or {}).get("number")
    if not number:
        print("pull request number not found in the event payload; skipping")
        return 0
    out = Path(os.environ.get("INPUT_OUT") or "receipts")
    ledger_path = out / "ledger.json"
    if not ledger_path.is_file():
        print(f"{ledger_path} not found; cannot comment", file=sys.stderr)
        return 2
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    body = render_summary(ledger, reasons=[])
    url = f"https://api.github.com/repos/{repo}/issues/{number}/comments"
    data = json.dumps({"body": body}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "grok-receipts-action",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"posted comment on PR #{number} (HTTP {resp.status})")
    except urllib.error.HTTPError as e:
        print(f"failed to post PR comment: HTTP {e.code}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
