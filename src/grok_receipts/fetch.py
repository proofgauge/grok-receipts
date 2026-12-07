"""Fetch public pages and save them as files (the only step that uses the network)."""

import datetime
import hashlib
import json
import urllib.request
from pathlib import Path

from . import __version__
from .htmltext import html_to_text

UA = f"grok-receipts/{__version__} (+deterministic source check)"


def fetch(url: str, source_id: str, sources_json, timeout=30):
    sources_json = Path(sources_json)
    base = sources_json.parent
    (base / "sources").mkdir(parents=True, exist_ok=True)
    status, body = None, b""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception as e:  # network errors are recorded, not raised
        status = f"error: {type(e).__name__}"
    entry = {"id": source_id, "url": url, "http_status": status,
             "fetched_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if status == 200:
        raw_path = base / "sources" / f"{source_id}.html"
        raw_path.write_bytes(body)
        text = html_to_text(body.decode("utf-8", errors="replace"))
        text_path = base / "sources" / f"{source_id}.txt"
        text_path.write_text(text, encoding="utf-8")
        entry["path"] = f"sources/{source_id}.txt"
        entry["sha256"] = hashlib.sha256(text_path.read_bytes()).hexdigest()
    else:
        entry["path"] = f"sources/{source_id}.txt"
    doc = json.loads(sources_json.read_text()) if sources_json.exists() else {"sources": []}
    doc["sources"] = [s for s in doc["sources"] if s["id"] != source_id] + [entry]
    doc["sources"].sort(key=lambda s: s["id"])
    sources_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return entry
