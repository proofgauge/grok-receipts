"""Render a ledger as Markdown and as a hand-off zip."""

import hashlib
from html import escape
import json
import shutil
import unicodedata
from pathlib import Path
import tempfile
import zipfile

from .verify import InputError, source_path

_MARK = {"match": "OK", "mismatch": "MISMATCH", "unverifiable": "CHECK BY HAND",
         "unreachable": "UNREACHABLE", "not_found": "NOT FOUND (declared)"}


def cell(value):
    """Render an input field as one plain Markdown table cell."""
    text = escape(" ".join(str(value).split()), quote=False)
    for char in "\\|[]*_`":
        text = text.replace(char, "\\" + char)
    return text


def describe_checks(claim, *, include_values=False):
    parts = []
    for check in claim["checks"]:
        kind = check["kind"]
        if check.get("scope"):
            kind += f"({check['scope']})"
        if include_values and "value" in check:
            value = cell(check["value"])
            kind += f" “{value}”" if check["kind"] == "quote" else f" {value}"
        label = kind + " → " + check["result"]
        if "span" in check:
            start, end = check["span"]
            label += f" @{start}..{end}"
        parts.append(label)
    if claim.get("note"):
        parts.append(cell(claim["note"]))
    return "<br>".join(parts)


def format_rate(ledger):
    counts = ledger["counts"]
    total = sum(counts.values()) - counts.get("not_found", 0)
    if not total:
        return "n/a"
    matched = counts.get("match", 0)
    # Truncate at two decimal places so a partial pass can never read 100%.
    hundredths = matched * 10000 // total
    return f"{hundredths / 100:g}% ({matched}/{total})"


def to_markdown(ledger: dict) -> str:
    L = []
    L.append(f"# Receipts for {cell(ledger.get('report_id') or 'report')}")
    L.append("")
    L.append(f"- Verdict: **{ledger['verdict']}**")
    L.append(f"- Claim match rate (excluding declared 'not found'): {format_rate(ledger)}")
    L.append("- Counts: " + ", ".join(f"{k}={v}" for k, v in ledger["counts"].items()))
    L.append(f"- Normalization rules: v{ledger['normalization_version']}")
    L.append("")
    if ledger["problems"]:
        L.append("## Needs fixing")
        L += [f"- {cell(p)}" for p in ledger["problems"]]
        L.append("")
    L.append("## Requirements")
    L.append("| id | question | answered | claims | labels |")
    L.append("|---|---|---|---|---|")
    for r in ledger["requirements"]:
        L.append(f"| {cell(r['id'])} | {cell(r['question'])} | {'yes' if r['has_answer'] else 'NO'} "
                 f"| {cell(', '.join(r['claims']))} | {', '.join(r['labels'])} |")
    L.append("")
    L.append("## Claims")
    L.append("| id | result | tier | source | checks |")
    L.append("|---|---|---|---|---|")
    for c in ledger["claims"]:
        checks = describe_checks(c, include_values=True)
        src = cell(c.get("url") or c.get("source") or "")
        L.append(f"| {cell(c['id'])} | {_MARK[c['result']]} | {cell(c.get('tier') or '')} | {src} | {checks} |")
    L.append("")
    L.append("Offsets @start..end count characters in the normalized source, starting at zero and excluding end.")
    L.append("")
    L.append("## What this does not check")
    L.append("- Whether the source itself is correct, or whether the claim interprets it correctly.")
    L.append("- Paraphrases. Only exact quotes (after fixed normalization) and numbers are matched.")
    L.append("- Numbers written as words (\"ten\") are not numbers to this tool.")
    L.append("- number(page) means the number was only looked for anywhere on the page, which is weaker than number(quote).")
    L.append("")
    return "\n".join(L)


def _source_files(ledger, base):
    """Preserve manifest paths, and only hand off the bytes actually verified."""
    included = set()
    for entry in ledger["sources"]:
        digest = entry.get("verified_sha256")
        if not digest:
            continue
        path = source_path(base, entry)
        name = path.relative_to(base).as_posix()
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise InputError(f"{entry['id']}: source changed while writing receipts")
        if name not in included:
            yield name, data
            included.add(name)


def _validate_outputs(targets, inputs):
    for target in targets:
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise InputError(f"{target.name}: choose a regular output file")
        for source in inputs:
            if (source.resolve() == target.resolve()
                    or (target.exists() and source.exists() and source.samefile(target))):
                raise InputError(f"{target.name}: output would replace an input file")


def _publish(stage, targets):
    backups = stage / "previous"
    backups.mkdir()
    for path in targets:
        if path.exists():
            shutil.copy2(path, backups / path.name)
            (stage / path.name).chmod(path.stat().st_mode & 0o777)
    published = []
    try:
        for path in targets:
            (stage / path.name).replace(path)
            published.append(path)
    except BaseException:
        for path in reversed(published):
            backup = backups / path.name
            if backup.exists():
                backup.replace(path)
            else:
                path.unlink(missing_ok=True)
        raise


def write_outputs(ledger: dict, out_dir, claims_path=None, sources_path=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "ledger.json": (json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(),
        "ledger.md": to_markdown(ledger).encode(),
    }
    zpath = out / "receipts.zip"
    inputs = [Path(path) for path in (claims_path, sources_path) if path]
    if sources_path:
        base = Path(sources_path).parent
        inputs.extend(source_path(base, entry) for entry in ledger["sources"])
    targets = [out / name for name in (*files, zpath.name)]
    _validate_outputs(targets, inputs)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        archive = Path(tmp) / zpath.name
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            # Archives may be unpacked on case-insensitive filesystems.
            members = set()
            directories = set()

            def add(name, data: bytes):
                key = unicodedata.normalize("NFC", name).casefold()
                parents = {p.as_posix() for p in Path(key).parents if p.as_posix() != "."}
                if key in members or key in directories or parents & members:
                    raise InputError(f"Conflicting receipt archive path: {name}")
                members.add(key)
                directories.update(parents)
                info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)

            for name, data in files.items():
                add(name, data)
            for name, path in (("claims.json", claims_path), ("sources.json", sources_path)):
                if path:
                    data = Path(path).read_bytes()
                    if hashlib.sha256(data).hexdigest() != ledger["input_sha256"][name]:
                        raise InputError(f"{name} changed while writing receipts")
                    add(name, data)
            if sources_path:
                for name, data in _source_files(ledger, Path(sources_path).parent):
                    add(name, data)
            add("READ_ME_FIRST.md", (
                "This archive is a verification ledger made by grok-receipts.\n"
                "Read ledger.md first. MISMATCH means a quote or number was absent under the recorded rules.\n"
                "CHECK BY HAND needs manual review. NOT FOUND (declared) records the report's own answer.\n"
                "Only text files read and verified for this report are included. See verified_sha256 in ledger.json.\n"
            ).encode())
        for name, data in files.items():
            (Path(tmp) / name).write_bytes(data)
        _validate_outputs(targets, inputs)
        _publish(Path(tmp), targets)
    return zpath
