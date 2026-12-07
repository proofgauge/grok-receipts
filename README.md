# grok-receipts

**Built with Grok.** Written with Grok Bot; meant to run next to Grok Bot. Verification calls no API and no model.

Receipts for AI research reports. For each claim, grok-receipts checks whether the quoted text and the numbers really appear in the saved source page. It uses fixed rules, so the same inputs always give the same result. If the report says something was not found, that is recorded as an answer, not hidden.

- Works on any report, whoever wrote it. You only need a list of claims (`claims.json`) and the saved pages.
- No API key. Python 3.9+ standard library only.
- One wrong quote or number marks the whole report **needs_fix**. Per-claim match rate is reported separately.
- Output: `ledger.md` (for people), `ledger.json` (for tools), `receipts.zip` (to hand to another AI or a colleague).

## 30-second demo

The demo checks a sample report about Grok's own documentation ([examples/grok-docs](examples/grok-docs)). It has two planted errors and one paraphrase with no quote.

```
pip install -e .
cd examples/grok-docs
./refetch.sh          # saves the public Grok docs pages into sources/
grok-receipts verify --claims claims.json --sources sources.json --out receipts
```

The fetched pages themselves are not in this repository (they belong to their publishers). Re-fetch them with `refetch.sh` before running the demo.

The result for the pages fetched on 2026-12-07 is in [receipts/ledger.md](examples/grok-docs/receipts/ledger.md): 7 OK, 2 MISMATCH (both planted errors), 1 CHECK BY HAND (the paraphrase), and 1 NOT FOUND (declared). The verdict is needs_fix. Those ledger files record short quotes, numbers, URLs and hashes only, not the full pages. If the docs change, the hashes in `sources.json` will not match your fetch. That is expected: the ledger records which version was checked.

## How it works

1. **Fetch** (the only step that uses the network): `grok-receipts fetch --id S1 --url <URL> --sources sources.json` saves the page as text and records its URL, HTTP status, time and SHA-256.
2. **List claims**: each claim has a requirement, a source id, a tier (`primary`, `secondary`, `estimate`), and an exact `quote` and/or `numbers`. A claim can instead be `"status": "not_found"`. Your Grok Bot can write this file; see [bot-template](bot-template/).
3. **Verify** (offline): quotes are matched after fixed normalization (Unicode NFKC, quote and dash forms, whitespace, case). Numbers given with a quote must appear inside that quote; numbers without a quote are only looked for page-wide, and the ledger says so.

Results per claim: `match`, `mismatch`, `unverifiable` (nothing checkable, or the file changed), `unreachable` (page not fetched), `not_found` (declared by the report).

## What it does not do

- It does not judge whether the source is right or whether the claim interprets it correctly.
- It does not understand paraphrases. They come out as CHECK BY HAND for a person to read.
- Numbers written as words ("ten") are not matched as numbers.

## Cost

Verification runs locally and uses no model. Fetching pages and writing claims in Grok Bot uses your own plan's usage. No extra API fees.

## Credits

The idea that every claim must be grounded in the given source, and that answering the request is checked separately, comes from Google DeepMind's FACTS Grounding (2024-12-17). This tool replaces the model judges with deterministic matching. See [docs/REFERENCES.md](docs/REFERENCES.md). All code here is new.

MIT License.


## GitHub Action

A composite action that runs the same deterministic check in GitHub Actions. It calls no API and no model. Checkout your repository first, then:

```yaml
name: receipts
on: [push, pull_request]
permissions:
  contents: read
  # pull-requests: write   # only if comment_on_pr is true
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: proofgauge/grok-receipts@v0.2.0
        id: receipts
        with:
          claims: path/to/claims.json
          sources: path/to/sources.json
          out: receipts
          refetch: false
          min_match_rate: "1.0"
          fail_on_mismatch: true
          upload_artifact: true
          comment_on_pr: false
      - run: echo "verdict ${{ steps.receipts.outputs.verdict }} rate ${{ steps.receipts.outputs.match_rate }}"
```

Inputs: `claims` and `sources` are required. `refetch` (default `false`) is the only option that uses the network. `min_match_rate` (0 to 1, default `1.0`) and `fail_on_mismatch` (default `true`) decide whether the job fails. `upload_artifact` (default `true`) uploads the ledger directory. `comment_on_pr` (default `false`) posts a summary on the pull request using `GITHUB_TOKEN` only (`github_token` input, default `github.token`). No other secrets are used. If you turn comments on, add `pull-requests: write` to the workflow `permissions`.

Outputs: `match_rate`, `mismatch_count`, `verdict`. The job summary also gets a Markdown table, and the ledger is written to `out`.

This repository runs the action against a self-written example.org fixture in `.github/workflows/action-self-test.yml`.

## 日本語での短い説明

grok-receipts は、AI の調査レポートに書かれた引用文と数字が、保存した出典ページに本当にあるかを、決まった規則で照合します。照合そのものに API もモデルも使いません。同じ入力なら、毎回同じ結果になります。

出典ページの全文は、著作権の都合でこのリポジトリに含めていません。デモは `examples/grok-docs/refetch.sh` で公開ページを取り直してから実行してください。2026-12-07 に取得したページに対する台帳（`ledger.md` / `ledger.json`）だけ同梱しています。GitHub Action もあり、同じ照合を CI で実行できます。照合に API もモデルも使いません。ライセンスは MIT です。
