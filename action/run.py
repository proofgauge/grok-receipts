"""GitHub Action entry point for grok-receipts.

No API keys and no model calls. Verification is offline. The only optional
network use is when the refetch input is true.
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import os
import sys
from pathlib import Path

# Allow running from a checkout without installation.
_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from grok_receipts.fetch import fetch
from grok_receipts.render import cell, describe_checks, format_rate, write_outputs
from grok_receipts.verify import InputError, verify


def _truthy(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off"):
        return False
    raise InputError(f"expected a boolean, got {value!r}")


def _parse_rate(value: str) -> Decimal:
    try:
        rate = Decimal(value.strip())
    except InvalidOperation as e:
        raise InputError(
            f"min_match_rate must be a number between 0 and 1, got {value!r}"
        ) from e
    if not rate.is_finite() or rate < 0 or rate > 1:
        raise InputError(f"min_match_rate must be between 0 and 1, got {value!r}")
    return rate


def fail_reasons(ledger: dict, min_match_rate: Decimal, fail_on_mismatch: bool) -> list:
    reasons = []
    missing = sum(not r["has_answer"] for r in ledger.get("requirements", []))
    if missing:
        reasons.append(f"{missing} unanswered requirement(s)")
    counts = ledger["counts"]
    mismatches = counts.get("mismatch", 0)
    if fail_on_mismatch and mismatches > 0:
        reasons.append(f"mismatch_count is {mismatches}")
    total = sum(counts.values()) - counts.get("not_found", 0)
    if total:
        rate = Fraction(counts.get("match", 0), total)
        if rate < min_match_rate:
            reasons.append(f"match_rate {rate} is below min_match_rate {min_match_rate}")
    return reasons


def _append(path, text: str) -> None:
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(text)


def write_outputs_file(path, values: dict) -> None:
    if not path:
        return
    _append(path, "".join(f"{k}={v}\n" for k, v in values.items()))


def render_summary(ledger: dict, reasons=None) -> str:
    reasons = reasons or []
    counts = ledger.get("counts") or {}
    mismatch = int(counts.get("mismatch", 0))
    lines = [
        "# grok-receipts",
        "",
        f"- Verdict: **{ledger.get('verdict')}**",
        f"- Match rate: {format_rate(ledger)} (declared 'not found' claims are excluded)",
        f"- Mismatch count: {mismatch}",
        f"- Counts: {', '.join(f'{k}={v}' for k, v in counts.items()) or 'none'}",
    ]
    if reasons:
        lines.append("- Job failed because: " + "; ".join(reasons))
    lines += ["", "## Claims", "", "| id | result | source | checks |", "|---|---|---|---|"]
    for c in ledger.get("claims") or []:
        checks = describe_checks(c)
        src = c.get("url") or c.get("source") or ""
        lines.append(f"| {cell(c['id'])} | {c['result']} | {cell(src)} | {checks} |")
    lines.extend(["", "@start..end uses normalized characters, zero-based and end-exclusive.", ""])
    return "\n".join(lines)


def refetch_sources(sources_path: Path) -> None:
    doc = json.loads(sources_path.read_text(encoding="utf-8"))
    errors = []
    for s in doc.get("sources") or []:
        sid, url = s.get("id"), s.get("url")
        if not sid or not url:
            errors.append(f"{sid or '?'}: missing id or url")
            continue
        entry = fetch(url, sid, sources_path)
        status = entry.get("http_status")
        if status != 200:
            errors.append(f"{sid}: HTTP {status}")
    if errors:
        raise InputError("refetch failed: " + "; ".join(errors))


def run(env: dict) -> int:
    claims = env.get("INPUT_CLAIMS", "").strip()
    sources = env.get("INPUT_SOURCES", "").strip()
    out = env.get("INPUT_OUT", "").strip() or "receipts"
    if not claims or not sources:
        print("inputs claims and sources are required", file=sys.stderr)
        return 3
    try:
        min_rate = _parse_rate(env.get("INPUT_MIN_MATCH_RATE", "1.0") or "1.0")
        fail_mismatch = _truthy(env.get("INPUT_FAIL_ON_MISMATCH", "true") or "true")
        if _truthy(env.get("INPUT_REFETCH", "false") or "false"):
            refetch_sources(Path(sources))
        ledger = verify(claims, sources)
        write_outputs(ledger, out, claims, sources)
    except (InputError, OSError) as e:
        print(f"input error: {e}", file=sys.stderr)
        return 3
    reasons = fail_reasons(ledger, min_rate, fail_mismatch)
    rate = ledger.get("claim_match_rate")
    outputs = {
        "match_rate": "" if rate is None else str(rate),
        "mismatch_count": str(int(ledger.get("counts", {}).get("mismatch", 0))),
        "verdict": str(ledger.get("verdict") or ""),
    }
    write_outputs_file(env.get("GITHUB_OUTPUT"), outputs)
    summary = render_summary(ledger, reasons)
    _append(env.get("GITHUB_STEP_SUMMARY"), summary)
    print(summary)
    for key, value in outputs.items():
        print(f"{key}={value}")
    if reasons:
        print("job failed: " + "; ".join(reasons), file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    return run(os.environ)


if __name__ == "__main__":
    sys.exit(main())
