# Changelog

## 0.2.0 - 2026-12-07

- Add a composite GitHub Action (`action.yml`) that verifies claims in CI, writes a job summary, and can upload the ledger as an artifact.
- Optional pull-request comment, using `GITHUB_TOKEN` only. The workflow needs `pull-requests: write` when that option is on.
- Add a self-test workflow on a self-written example.org fixture (`examples/self-test/`).
- Job fail rules are configurable: `min_match_rate` and `fail_on_mismatch`.

## 0.1.0 - 2026-12-07

- Initial release: deterministic quote and number checks, CLI, and the Grok docs demo (pages not vendored).
