# File formats and matching rules

Both inputs are UTF-8 JSON objects. A leading UTF-8 BOM is accepted. IDs are nonempty strings and unique within each list. Duplicate JSON keys, nonfinite values and malformed records are input errors. The CLI returns 3 for these, 1 for a completed verification that needs fixes, and 0 for a pass.

## `claims.json`

```json
{
  "report_id": "sample",
  "requirements": [{"id": "R1", "question": "What are the plan terms?"}],
  "claims": [
    {"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary",
     "statement": "Daily allowance and discount",
     "quote": "The plan includes 1,000 requests per day and a 7% discount.",
     "numbers": ["1,000", "7%"]},
    {"id": "C2", "requirement": "R1", "status": "not_found", "note": "No annual price given."}
  ]
}
```

- `claims` is required. `requirements` is optional. A report with neither claims nor requirements is invalid. A requirement with no claim fails verification, including in CI.
- An answered claim needs a known `source` ID and a `tier` of `primary` (publisher or owner), `secondary` (another reporter) or `estimate` (modelled or guessed). A supplied `requirement` must be a known ID.
- A claim may use a quote, numbers, or both. With neither it receives `unverifiable`. A `statement` is context for reviewers. Its meaning is never inferred.
- A declared `not_found` answers a requirement and stays out of the match rate. It cannot include a quote or numbers to verify.
- `numbers` must be an array of strings or JSON numbers. Prefer strings for signs, currency, grouping, percentages and long values. JSON decimal literals retain their original spelling as strings in the ledger.

## `sources.json`

```json
{
  "sources": [
    {"id": "S1", "path": "sources/plan.txt", "http_status": 200}
  ]
}
```

Save the source as UTF-8 plain text beside the manifest under `sources/plan.txt`. Paths use `/` and must stay inside the manifest directory. Parent references, absolute paths and the reserved archive names `claims.json`, `sources.json`, `ledger.json`, `ledger.md` and `READ_ME_FIRST.md` are invalid. The fetch command also records `url`, `fetched_at` (UTC) and `sha256`. An absent status means 200. An empty `sources` list works for reports consisting entirely of declared misses.

A missing or unreadable file or a failed HTTP status gives `unreachable`. Invalid UTF-8 or a mismatch with the manifest digest gives `unverifiable`. Each referenced source ID is read once per verification. A matching digest proves only that the bytes match the manifest.

## Normalization v3

1. Normalize the saved text and quote with NFKC, preserving Unicode “Other Number” characters (including superscripts, subscripts and vulgar fractions) and raised or lowered signs. Unify quotes and prose dashes, collapse whitespace and apply Unicode case folding. Figure, en and em dashes before amounts are ambiguous and supply no numeric evidence. A true minus (`−`) or ASCII minus (`-`) still works. A quote needs a letter or digit.
2. Find the first complete occurrence. Skip hits that cut words, contractions, hyphenated words or numeric tokens. Japanese kana and common CJK ideographs can touch a match without intervening spaces. This is a character rule with no dictionary or semantic analysis.
3. Compare numeric values using exact decimals and the same unit marker. With a quote, only tokens wholly within its matched source span count. A missing or empty quote supplied by the caller never falls back to the rest of the page. Omitting `quote` permits a weaker `page` search.

| Source text | Claim evidence | Outcome |
|---|---|---|
| `17%` | quote `7%` | mismatch |
| `17% then 7%` | quote `7%` and number `7.0%` | match at the second occurrence |
| `7%` | number `7` | mismatch |
| `−５` | number `5` | mismatch |
| `10⁶` | quote `106` or number `106` | mismatch |
| `$500¹` | literal quote `$500¹` | match, footnote needs human review |
| `Total — $125` | number `-$125` | mismatch |
| `$1,200.00` | number `$1200` | match |
| `1,200` | number `1,20,0` | unverifiable |
| `The fee is $7. Tax is 5%.` | quote `The fee is $7.` and number `5%` | mismatch |

Supported numbers use decimal digits, an optional sign and a decimal point. Thousands groups use a consistent comma or space and three digits per group. A currency prefix (`$`, `€`, `£`, `¥`) or suffix (`%`, `円`) is significant. No unit conversion is performed. Write `7%` for seven percent. An explicit plus sign has the same numeric value as an unsigned positive number.

Scientific notation, numeric dates, ranges, ratios, malformed groups and other unsupported number spellings cannot be used as numeric evidence. The scanner conservatively skips ambiguous sequences such as `1 - 2`. A literal quote can still document those sequences for human review. Words and nearby units such as `USD` or `hours` and the relationship between numbers are outside the numeric check. Use a complete quote for context. A match alone cannot establish the truth of the report.

## `ledger.json` and `receipts.zip`

The ledger keeps `grok-receipts/ledger@1` with `normalization_version` set to `"3"`. Additional fields make the evidence inspectable.

- `verdict`, `problems`, `counts`, `requirements` and `claims` summarize the results. Requirement labels include `no_primary_source` and `answered_as_not_found`.
- A matching check includes `span: [start, end]`. These are zero-based, end-exclusive character offsets into `normalize_text(source_text)`, after removing any file BOM. They are neither byte offsets nor raw file positions. Markdown shows `@start..end`.
- `claim_match_rate` divides matches by all claims except `not_found`. It is null when the denominator is zero. CI compares exact counts to the configured minimum. The human-readable percentage is truncated to two decimals and includes the fraction.
- `input_sha256` records the two input files. Each successfully read and checked text has `verified_sha256`, including when the manifest supplied no digest. The ZIP keeps only these source texts at their manifest-relative paths. A change to checked bytes during packaging stops the handoff. The ZIP also contains the original JSON inputs, including metadata for unused sources. Review its contents before sharing.
- Sorted JSON keys and fixed ZIP timestamps keep repeat runs reproducible in the same runtime. The bundled historical Grok demo uses normalization v1. Results and offsets can differ between versions.
