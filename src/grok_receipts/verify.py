"""Deterministic verification of claims against saved source text.

Inputs are plain files. Nothing here touches the network or calls a model.
"""

import hashlib
import json
from pathlib import Path

from .normalize import NORMALIZATION_VERSION, normalize_text, numbers_in, parse_number

TIERS = ("primary", "secondary", "estimate")
LEDGER_FORMAT = "grok-receipts/ledger@1"


class InputError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError(f"{path}: not valid JSON ({e})") from e


def _validate(claims_doc, sources_doc):
    errors = []
    reqs = claims_doc.get("requirements", [])
    req_ids = [r.get("id") for r in reqs]
    if len(set(req_ids)) != len(req_ids):
        errors.append("duplicate requirement id")
    src_ids = [s.get("id") for s in sources_doc.get("sources", [])]
    if len(set(src_ids)) != len(src_ids):
        errors.append("duplicate source id")
    seen = set()
    for c in claims_doc.get("claims", []):
        cid = c.get("id")
        if not cid or cid in seen:
            errors.append(f"missing or duplicate claim id: {cid!r}")
        seen.add(cid)
        status = c.get("status", "answered")
        if status not in ("answered", "not_found"):
            errors.append(f"{cid}: status must be 'answered' or 'not_found'")
        if c.get("requirement") and c["requirement"] not in req_ids:
            errors.append(f"{cid}: unknown requirement {c['requirement']!r}")
        if status == "answered":
            if c.get("tier") not in TIERS:
                errors.append(f"{cid}: tier must be one of {TIERS}")
            if not c.get("source"):
                errors.append(f"{cid}: answered claim needs a source id")
            elif c["source"] not in src_ids:
                errors.append(f"{cid}: unknown source {c['source']!r}")
    if errors:
        raise InputError("; ".join(errors))


def _check_claim(c, sources, base):
    status = c.get("status", "answered")
    out = {
        "id": c["id"],
        "requirement": c.get("requirement"),
        "statement": c.get("statement", ""),
        "tier": c.get("tier"),
        "source": c.get("source"),
        "checks": [],
    }
    if status == "not_found":
        out["result"] = "not_found"
        out["note"] = c.get("note", "declared as not found by the report")
        return out

    src = sources[c["source"]]
    out["url"] = src.get("url")
    text_path = base / src["path"]
    if src.get("http_status", 200) != 200 or not text_path.exists():
        out["result"] = "unreachable"
        out["note"] = f"source text missing or HTTP {src.get('http_status')}"
        return out
    if src.get("sha256") and sha256_file(text_path) != src["sha256"]:
        out["result"] = "unverifiable"
        out["note"] = "source file hash does not match manifest"
        return out

    raw = text_path.read_text(encoding="utf-8")
    norm = normalize_text(raw)
    nums = set(numbers_in(raw))

    quote = c.get("quote")
    if quote:
        ok = normalize_text(quote) in norm
        out["checks"].append({"kind": "quote", "value": quote, "result": "match" if ok else "mismatch"})
    # With a quote, a number must appear inside the quote (and the quote in the page).
    # Without a quote, the number is only checked page-wide, which is weaker; the scope is recorded.
    quote_nums = set(numbers_in(quote)) if quote else None
    for n in c.get("numbers", []) or []:
        v = parse_number(n)
        if v is None:
            out["checks"].append({"kind": "number", "value": n, "scope": None, "result": "unverifiable"})
            continue
        if quote_nums is not None:
            ok = v in quote_nums and out["checks"][0]["result"] == "match"
            out["checks"].append({"kind": "number", "value": n, "scope": "quote", "result": "match" if ok else "mismatch"})
        else:
            out["checks"].append({"kind": "number", "value": n, "scope": "page", "result": "match" if v in nums else "mismatch"})

    results = [k["result"] for k in out["checks"]]
    if not results:
        out["result"] = "unverifiable"
        out["note"] = "no quote or number to check; a person must read the source"
    elif "mismatch" in results:
        out["result"] = "mismatch"
    elif "unverifiable" in results:
        out["result"] = "unverifiable"
    else:
        out["result"] = "match"
    return out


def verify(claims_path, sources_path):
    """Return a ledger dict. Same inputs always give the same ledger."""
    claims_path, sources_path = Path(claims_path), Path(sources_path)
    claims_doc = load_json(claims_path)
    sources_doc = load_json(sources_path)
    _validate(claims_doc, sources_doc)
    base = sources_path.parent
    sources = {s["id"]: s for s in sources_doc.get("sources", [])}

    claims = [_check_claim(c, sources, base) for c in claims_doc.get("claims", [])]

    requirements = []
    for r in claims_doc.get("requirements", []):
        mine = [c for c in claims if c["requirement"] == r["id"]]
        answered = any(c["result"] in ("match", "mismatch", "unverifiable", "unreachable", "not_found") for c in mine)
        matched = [c for c in mine if c["result"] == "match"]
        labels = []
        if matched and all(c["tier"] != "primary" for c in matched):
            labels.append("no_primary_source")
        if any(c["result"] == "not_found" for c in mine) and not matched:
            labels.append("answered_as_not_found")
        requirements.append({
            "id": r["id"],
            "question": r.get("question", ""),
            "has_answer": bool(mine) and answered,
            "claims": [c["id"] for c in mine],
            "labels": labels,
        })

    counts = {}
    for c in claims:
        counts[c["result"]] = counts.get(c["result"], 0) + 1
    checkable = [c for c in claims if c["result"] != "not_found"]
    match_rate = (sum(1 for c in checkable if c["result"] == "match") / len(checkable)) if checkable else None

    problems = []
    for c in claims:
        if c["result"] in ("mismatch", "unverifiable", "unreachable"):
            problems.append(f"claim {c['id']}: {c['result']}")
    for r in requirements:
        if not r["has_answer"]:
            problems.append(f"requirement {r['id']}: no answer (not even 'not found')")

    return {
        "format": LEDGER_FORMAT,
        "normalization_version": NORMALIZATION_VERSION,
        "report_id": claims_doc.get("report_id"),
        "verdict": "pass" if not problems else "needs_fix",
        "problems": problems,
        "counts": dict(sorted(counts.items())),
        "claim_match_rate": None if match_rate is None else round(match_rate, 4),
        "requirements": requirements,
        "claims": claims,
        "sources": [
            {k: s.get(k) for k in ("id", "url", "path", "sha256", "fetched_at", "http_status")}
            for s in sources_doc.get("sources", [])
        ],
    }
