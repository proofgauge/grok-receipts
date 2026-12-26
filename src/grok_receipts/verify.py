"""Deterministic verification of claims against saved source text.

Inputs are plain files. Nothing here touches the network or calls a model.
"""

import hashlib
import json
from pathlib import Path, PureWindowsPath

from .normalize import NORMALIZATION_VERSION, SourceText, normalize_text, parse_quantity

TIERS = ("primary", "secondary", "estimate")
LEDGER_FORMAT = "grok-receipts/ledger@1"


class InputError(ValueError):
    pass


class _DecimalLiteral(str):
    """Keep JSON decimal spelling for exact matching, distinct from user strings."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json_object(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise InputError(f"duplicate key {key!r}")
        # json.loads accepts escaped lone surrogates which cannot be written as UTF-8.
        for item in value if isinstance(value, list) else (value,):
            if isinstance(item, str):
                item.encode("utf-8")
        obj[key] = value
    return obj


def _invalid_constant(value):
    raise InputError(f"non-finite JSON number {value}")


def _read_input(path):
    try:
        # Preserve every decimal digit before comparing the number to a source.
        data = Path(path).read_bytes()
        doc = json.loads(data.decode("utf-8-sig"), parse_float=_DecimalLiteral,
                         parse_constant=_invalid_constant, object_pairs_hook=_json_object)
    except (OSError, ValueError, RecursionError) as e:
        raise InputError(f"{path}: cannot read JSON ({e})") from e
    return doc, hashlib.sha256(data).hexdigest()


def load_json(path):
    return _read_input(path)[0]


def _nonempty(value):
    return type(value) is str and value.strip()


def _records(doc, key):
    if not isinstance(doc, dict) or not isinstance(doc.get(key), list):
        raise InputError(f"expected an object with a {key} array")
    ids = set()
    for record in doc[key]:
        if not isinstance(record, dict) or not _nonempty(record.get("id")):
            raise InputError(f"each entry in {key} needs a nonempty string id")
        if record["id"] in ids:
            raise InputError(f"duplicate id {record['id']!r} in {key}")
        ids.add(record["id"])
    return ids


def _text_fields(record, *fields):
    for key in fields:
        if key in record and type(record[key]) is not str:
            raise InputError(f"{record.get('id', 'report')}: {key} must be a string")


def _validate(claims_doc, sources_doc):
    claim_ids = _records(claims_doc, "claims")
    req_ids = _records(claims_doc, "requirements") if "requirements" in claims_doc else set()
    src_ids = _records(sources_doc, "sources")
    if not claim_ids and not req_ids:
        raise InputError("report has neither claims nor requirements")
    _text_fields(claims_doc, "report_id")
    for req in claims_doc.get("requirements", []):
        _text_fields(req, "question")
    for source in sources_doc["sources"]:
        _text_fields(source, "url", "fetched_at", "sha256")
        if not _nonempty(source.get("path")):
            raise InputError(f"{source['id']}: expected a source text path")
        if "http_status" in source and type(source["http_status"]) not in (str, int):
            raise InputError(f"{source['id']}: invalid http_status")
    for c in claims_doc["claims"]:
        cid = c["id"]
        _text_fields(c, "requirement", "source", "statement", "tier", "note", "quote")
        if "requirement" in c and c["requirement"] not in req_ids:
            raise InputError(f"{cid}: unknown requirement {c['requirement']!r}")
        numbers = c.get("numbers", [])
        if not isinstance(numbers, list) or any(type(n) not in (str, int, _DecimalLiteral) for n in numbers):
            raise InputError(f"{cid}: numbers must be an array of strings or numbers")
        status = c.get("status", "answered")
        if status == "not_found":
            if "quote" in c or numbers:
                raise InputError(f"{cid}: not_found cannot include a quote or numbers")
            continue
        if status != "answered":
            raise InputError(f"{cid}: status must be 'answered' or 'not_found'")
        if c.get("tier") not in TIERS:
            raise InputError(f"{cid}: tier must be one of {TIERS}")
        if c.get("source") not in src_ids:
            raise InputError(f"{cid}: expected a known source id")


def source_path(base, entry):
    """Resolve portable paths within the manifest directory for reading and packing."""
    name = entry["path"]
    if PureWindowsPath(name).anchor or "\\" in name or "\0" in name or ".." in Path(name).parts:
        raise InputError(f"{entry['id']}: expected a relative source path inside the manifest directory")
    reserved = {"claims.json", "sources.json", "ledger.json", "ledger.md", "read_me_first.md"}
    if not Path(name).parts or Path(name).parts[0].casefold() in reserved:
        raise InputError(f"{entry['id']}: invalid or reserved receipt path")
    path = base / name
    try:
        path.resolve().relative_to(base.resolve())
    except (ValueError, RuntimeError, OSError) as e:
        raise InputError(f"{entry['id']}: cannot resolve source inside the manifest directory") from e
    return path


def _read_source(src, base):
    if src.get("http_status", 200) != 200:
        return None, "unreachable", f"source HTTP {src['http_status']}"
    try:
        path = base / src["path"]
        if not path.is_file():
            return None, "unreachable", "missing source text file"
        data = path.read_bytes()
    except OSError:
        return None, "unreachable", "source text missing or unreadable"
    digest = hashlib.sha256(data).hexdigest()
    if "sha256" in src and digest != src["sha256"]:
        return None, "unverifiable", "source file hash does not match manifest"
    try:
        page = SourceText(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return None, "unverifiable", "source text is not valid UTF-8"
    src["verified_sha256"] = digest
    return page, None, None


def _check_claim(c, sources, base, cache):
    out = {
        "id": c["id"],
        "requirement": c.get("requirement"),
        "statement": c.get("statement", ""),
        "tier": c.get("tier"),
        "source": c.get("source"),
        "checks": [],
    }
    if c.get("status") == "not_found":
        out["result"] = "not_found"
        out["note"] = c.get("note", "declared as not found by the report")
        return out

    src = sources[c["source"]]
    out["url"] = src.get("url")
    if src["id"] not in cache:
        cache[src["id"]] = _read_source(src, base)
    page, error, note = cache[src["id"]]
    if error:
        out.update(result=error, note=note)
        return out

    # A failed or empty quotation must never fall back to a page-wide search.
    quoted = "quote" in c
    span = None
    quote_result = None
    if quoted:
        quote = normalize_text(c["quote"])
        if not any(char.isalnum() for char in quote):
            quote_result = "unverifiable"
            out["note"] = "quote needs at least one letter or digit"
        else:
            span = page.quote_span(quote)
            quote_result = "match" if span else "mismatch"
        check = {"kind": "quote", "value": c["quote"], "result": quote_result}
        if span:
            check["span"] = list(span)
        out["checks"].append(check)

    if c.get("numbers"):
        evidence = page.evidence(span) if span or not quoted else {}
        for n in c["numbers"]:
            quantity = parse_quantity(n)
            check = {"kind": "number", "value": n, "scope": "quote" if quoted else "page"}
            if quantity is None or (quoted and quote_result == "unverifiable"):
                check["result"] = "unverifiable"
            elif quantity in evidence:
                check.update(result="match", span=evidence[quantity])
            else:
                check["result"] = "mismatch"
            out["checks"].append(check)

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
    claims_doc, claims_digest = _read_input(claims_path)
    sources_doc, sources_digest = _read_input(sources_path)
    _validate(claims_doc, sources_doc)
    base = sources_path.parent
    sources = {s["id"]: s for s in sources_doc["sources"]}
    for source in sources.values():
        source.pop("verified_sha256", None)
        source_path(base, source)

    cache = {}
    claims = [_check_claim(c, sources, base, cache) for c in claims_doc["claims"]]

    requirements = []
    for r in claims_doc.get("requirements", []):
        mine = [c for c in claims if c["requirement"] == r["id"]]
        matched = [c for c in mine if c["result"] == "match"]
        labels = []
        if matched and all(c["tier"] != "primary" for c in matched):
            labels.append("no_primary_source")
        if any(c["result"] == "not_found" for c in mine) and not matched:
            labels.append("answered_as_not_found")
        requirements.append({
            "id": r["id"],
            "question": r.get("question", ""),
            "has_answer": bool(mine),
            "claims": [c["id"] for c in mine],
            "labels": labels,
        })

    counts = {}
    for c in claims:
        counts[c["result"]] = counts.get(c["result"], 0) + 1
    checkable = len(claims) - counts.get("not_found", 0)
    match_rate = counts.get("match", 0) / checkable if checkable else None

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
        "input_sha256": {"claims.json": claims_digest, "sources.json": sources_digest},
        "report_id": claims_doc.get("report_id"),
        "verdict": "pass" if not problems else "needs_fix",
        "problems": problems,
        "counts": dict(sorted(counts.items())),
        "claim_match_rate": match_rate,
        "requirements": requirements,
        "claims": claims,
        "sources": [
            {k: s.get(k) for k in ("id", "url", "path", "sha256", "verified_sha256", "fetched_at", "http_status")}
            for s in sources.values()
        ],
    }
