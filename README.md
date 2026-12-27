# grok-receipts

**Originally built with Grok Bot.** Verification runs locally and calls no API or model.

Receipts for AI research reports. For each claim, grok-receipts checks whether the quoted text and the numbers really appear in the saved source page. It uses fixed rules, so the same inputs always give the same result. If the report says something was not found, that is recorded as an answer, not hidden.

- Works on any report, whoever wrote it. You only need a list of claims (`claims.json`) and the saved pages.
- No API key. Python 3.9+ standard library only.
- One wrong quote or number marks the whole report **needs_fix**. Per-claim match rate is reported separately.
- Output: `ledger.md` (for people), `ledger.json` (for tools), `receipts.zip` (to hand to another AI or a colleague).

## Offline demo

From the repository root, use the included synthetic sample and Python 3.9 or newer.

```sh
PYTHONPATH=src python3 -m grok_receipts.cli verify \
  --claims examples/self-test/claims-pass.json \
  --sources examples/self-test/sources.json \
  --out receipts
```

Open `receipts/ledger.md` to inspect each check. Replace `claims-pass.json` with `claims-mismatch.json` to see a failed check and exit code 1. Use a different `--out` directory to keep both runs. Run all offline tests with `PYTHONPATH=src python3 -m unittest discover -s tests -v`.

The ZIP contains the original report inputs and full text of sources used for verification. Review it before sharing or uploading it as a CI artifact.

## Historical Grok documentation demo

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
3. **Verify** offline. Normalization v3 checks complete quote boundaries, signs and unit markers. `7%` cannot match part of `17%`, and `$7`, `7` and `7%` are distinct. Numeric comparisons use exact decimals. A quoted number must occur within the matched source span. Without a quote, a weaker page-wide search is recorded.

Check footnotes and exponents by hand. The verifier preserves `$500¹` and `10⁶` in literal quotes and rejects `$5001` and `106` as evidence for them. Full-width decimals such as `１２５` still match `125`.

Every match records the normalized source offsets. See [file formats and examples](docs/FORMAT.md) for supported number spellings, how to read offsets and limitations.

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

The example pins the historical v0.2.0 release. To try the changes in this checkout, see the local `uses: ./` example in [the self-test workflow](.github/workflows/action-self-test.yml). For another repository, pin a reviewed commit containing the changes.

The current checkout compares `min_match_rate` against exact counts. A requirement without any answer always fails the job, even with relaxed thresholds. An explicit `not_found` counts as an answer. Outputs are `match_rate`, `mismatch_count` and `verdict`. The summary includes a Markdown table, and the ledger is written to `out`.

This repository runs the action against a self-written example.org fixture in `.github/workflows/action-self-test.yml`.

## 日本語での短い説明

grok-receipts は、AI の調査レポートに書かれた引用文と数字が、保存した出典ページに本当にあるかを、決まった規則で照合します。照合そのものに API もモデルも使いません。同じ入力なら、毎回同じ結果になります。

上の「Offline demo」は同梱の架空データだけで実行できます。照合規則 v3 は `17%` の一部を `7%` と誤認せず、符号や通貨、割合も区別します。`10⁶` の指数や `$500¹` の脚注はそのまま引用し、意味は人が確認してください。引用文を指定した場合は、出典中でその引用文に一致した範囲に数字があるかを確認します。台帳の `@開始..終了` は正規化後の文字位置で、先頭を 0 とし、終了位置の文字を含みません。

検証用 ZIP には入力ファイルと照合に使った出典の全文が入ります。共有前に内容と利用条件をご確認ください。実在する Grok の文書を使った旧デモは、2026-12-07 に照合した台帳のみ同梱しています。ライセンスは MIT です。

## Replacing an evidence bundle

Use a separate output folder for each set of inputs. The verifier checks
that no output would replace a manifest, claim list or source. It rejects
archive entries that collide after Unicode normalization and case folding,
including file/directory conflicts. It prepares both ledgers and the ZIP
before replacing them, and restores earlier files after a failed rename.
Keep room for temporary backups. Concurrent writers and a power failure
during publication still require separate recovery.
