"""Render a ledger as Markdown and as a hand-off zip."""

import json
import zipfile
from pathlib import Path

_MARK = {"match": "OK", "mismatch": "MISMATCH", "unverifiable": "CHECK BY HAND",
         "unreachable": "UNREACHABLE", "not_found": "NOT FOUND (declared)"}


def to_markdown(ledger: dict) -> str:
    L = []
    L.append(f"# Receipts for {ledger.get('report_id') or 'report'}")
    L.append("")
    L.append(f"- Verdict: **{ledger['verdict']}**")
    rate = ledger["claim_match_rate"]
    L.append(f"- Claim match rate (excluding declared 'not found'): {'n/a' if rate is None else f'{rate:.0%}'}")
    L.append(f"- Counts: " + ", ".join(f"{k}={v}" for k, v in ledger["counts"].items()))
    L.append(f"- Normalization rules: v{ledger['normalization_version']}")
    L.append("")
    if ledger["problems"]:
        L.append("## Needs fixing")
        L += [f"- {p}" for p in ledger["problems"]]
        L.append("")
    L.append("## Requirements")
    L.append("| id | question | answered | claims | labels |")
    L.append("|---|---|---|---|---|")
    for r in ledger["requirements"]:
        L.append(f"| {r['id']} | {r['question']} | {'yes' if r['has_answer'] else 'NO'} | {', '.join(r['claims'])} | {', '.join(r['labels'])} |")
    L.append("")
    L.append("## Claims")
    L.append("| id | result | tier | source | checks |")
    L.append("|---|---|---|---|---|")
    for c in ledger["claims"]:
        checks = "; ".join(
            f"{k['kind']}{'(' + k['scope'] + ')' if k.get('scope') else ''}={k['result']}" for k in c["checks"]
        ) or c.get("note", "")
        L.append(f"| {c['id']} | {_MARK.get(c['result'], c['result'])} | {c.get('tier') or ''} | {c.get('url') or ''} | {checks} |")
    L.append("")
    L.append("## What this does not check")
    L.append("- Whether the source itself is correct, or whether the claim interprets it correctly.")
    L.append("- Paraphrases. Only exact quotes (after fixed normalization) and numbers are matched.")
    L.append("- Numbers written as words (\"ten\") are not numbers to this tool.")
    L.append("- number(page) means the number was only looked for anywhere on the page, which is weaker than number(quote).")
    L.append("")
    return "\n".join(L)


def write_outputs(ledger: dict, out_dir, claims_path=None, sources_path=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "ledger.md").write_text(to_markdown(ledger), encoding="utf-8")
    zpath = out / "receipts.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        def add(name, data: bytes):
            info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))  # fixed time: reproducible zip
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        add("ledger.json", (out / "ledger.json").read_bytes())
        add("ledger.md", (out / "ledger.md").read_bytes())
        if claims_path:
            add("claims.json", Path(claims_path).read_bytes())
        if sources_path:
            sp = Path(sources_path)
            add("sources.json", sp.read_bytes())
            for s in ledger["sources"]:
                p = sp.parent / s["path"]
                if p.exists():
                    add(f"sources/{Path(s['path']).name}", p.read_bytes())
        add("READ_ME_FIRST.md", (
            "This archive is a verification ledger made by grok-receipts.\n"
            "Read ledger.md first. 'MISMATCH' means the quote or number was not found in the saved source text.\n"
            "'CHECK BY HAND' means the tool could not decide. 'NOT FOUND (declared)' means the report said it found nothing.\n"
        ).encode())
    return zpath
