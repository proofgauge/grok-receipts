"""Command line: grok-receipts fetch | verify"""

import argparse
import sys

from .fetch import fetch
from .render import write_outputs
from .verify import InputError, verify


def main(argv=None):
    ap = argparse.ArgumentParser(prog="grok-receipts", description="Deterministic receipts for AI research reports.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="save a public page as a source file")
    f.add_argument("--id", required=True)
    f.add_argument("--url", required=True)
    f.add_argument("--sources", required=True, help="path to sources.json (created if missing)")
    v = sub.add_parser("verify", help="check claims against saved sources (no network)")
    v.add_argument("--claims", required=True)
    v.add_argument("--sources", required=True)
    v.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "fetch":
        e = fetch(a.url, a.id, a.sources)
        print(f"{e['id']}: HTTP {e['http_status']} -> {e.get('path')}")
        return 0 if e["http_status"] == 200 else 2
    try:
        ledger = verify(a.claims, a.sources)
        z = write_outputs(ledger, a.out, a.claims, a.sources)
    except (InputError, OSError) as e:
        print(f"input error: {e}", file=sys.stderr)
        return 3
    print(f"verdict: {ledger['verdict']}  counts: {ledger['counts']}  -> {z}")
    return 0 if ledger["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
