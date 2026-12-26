# Changelog

## Unreleased

- Normalization v2 checks complete quote boundaries and compares exact decimal values with their sign and unit markers. Successful checks include normalized source offsets.
- Invalid report structures, duplicate JSON keys and contradictory declared misses now give input errors. Empty quotes require manual review.
- The ledger records input digests. Archives preserve manifest paths and include only verified source files. A file change during packaging stops the handoff.
- CI checks unrounded counts, validates threshold settings and fails on unanswered requirements. Markdown includes the exact fraction and evidence offsets.
- Added a fully offline CLI walkthrough. Existing historical demo ledgers retain their recorded v1 rules.

## 0.2.0 - 2026-12-07

- Add a composite GitHub Action (`action.yml`) that verifies claims in CI, writes a job summary, and can upload the ledger as an artifact.
- Optional pull-request comment, using `GITHUB_TOKEN` only. The workflow needs `pull-requests: write` when that option is on.
- Add a self-test workflow on a self-written example.org fixture (`examples/self-test/`).
- Job fail rules are configurable: `min_match_rate` and `fail_on_mismatch`.

## 0.1.0 - 2026-12-07

- Initial release: deterministic quote and number checks, CLI, and the Grok docs demo (pages not vendored).
