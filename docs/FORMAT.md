# File formats

## claims.json
```json
{
  "report_id": "any-id",
  "requirements": [{"id": "R1", "question": "What was asked"}],
  "claims": [
    {"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary",
     "statement": "What the report says", "quote": "exact text from the page", "numbers": ["1,000", "7%"]},
    {"id": "C2", "requirement": "R1", "status": "not_found", "note": "why"}
  ]
}
```
- `tier`: `primary` (the publisher or owner says it), `secondary` (someone reporting on it), `estimate` (modelled or guessed numbers).
- A requirement with no claim at all fails the report. Write a `not_found` claim instead.

## sources.json
Written by `grok-receipts fetch`. Each entry: `id`, `url`, `path`, `sha256`, `fetched_at` (UTC), `http_status`.

## ledger.json (format `grok-receipts/ledger@1`)
`verdict` (`pass` or `needs_fix`), `problems`, `counts`, `claim_match_rate`, `requirements[]` (with `labels` such as `no_primary_source`, `answered_as_not_found`), `claims[]` (with `checks[]`), `sources[]`. Keys are sorted, and the zip uses fixed timestamps, so identical inputs give byte-identical outputs.
