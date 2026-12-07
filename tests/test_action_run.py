"""Tests for the GitHub Action runner (no network, no model)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "action"))
sys.path.insert(0, str(ROOT / "src"))

from run import fail_reasons, render_summary, run  # noqa: E402


FIXTURE = ROOT / "examples" / "self-test"


class ActionRunTests(unittest.TestCase):
    def _env(self, tmp, claims, **inputs):
        env = {
            "INPUT_CLAIMS": str(FIXTURE / claims),
            "INPUT_SOURCES": str(FIXTURE / "sources.json"),
            "INPUT_OUT": str(Path(tmp) / "receipts"),
            "INPUT_REFETCH": "false",
            "INPUT_MIN_MATCH_RATE": inputs.get("min_match_rate", "1.0"),
            "INPUT_FAIL_ON_MISMATCH": inputs.get("fail_on_mismatch", "true"),
            "GITHUB_STEP_SUMMARY": str(Path(tmp) / "summary.md"),
            "GITHUB_OUTPUT": str(Path(tmp) / "output.txt"),
        }
        return env

    def test_pass_fixture_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(tmp, "claims-pass.json")
            self.assertEqual(run(env), 0)
            out = Path(env["GITHUB_OUTPUT"]).read_text(encoding="utf-8")
            self.assertIn("verdict=pass", out)
            self.assertIn("mismatch_count=0", out)
            self.assertIn("match_rate=1.0", out)
            summary = Path(env["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
            self.assertIn("Verdict: **pass**", summary)
            self.assertTrue((Path(tmp) / "receipts" / "ledger.json").is_file())

    def test_mismatch_fails_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(tmp, "claims-mismatch.json")
            self.assertEqual(run(env), 1)
            out = Path(env["GITHUB_OUTPUT"]).read_text(encoding="utf-8")
            self.assertIn("verdict=needs_fix", out)
            self.assertIn("mismatch_count=1", out)

    def test_mismatch_allowed_when_thresholds_relax(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(
                tmp,
                "claims-mismatch.json",
                min_match_rate="0.0",
                fail_on_mismatch="false",
            )
            self.assertEqual(run(env), 0)
            out = Path(env["GITHUB_OUTPUT"]).read_text(encoding="utf-8")
            self.assertIn("verdict=needs_fix", out)
            self.assertIn("mismatch_count=1", out)

    def test_min_match_rate_can_fail_without_mismatch_flag(self):
        reasons = fail_reasons(
            {"counts": {"match": 1, "mismatch": 1}, "claim_match_rate": 0.5},
            min_match_rate=1.0,
            fail_on_mismatch=False,
        )
        self.assertTrue(any("match_rate" in r for r in reasons))

    def test_invalid_min_match_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(tmp, "claims-pass.json", min_match_rate="2")
            self.assertEqual(run(env), 3)

    def test_render_summary_has_table(self):
        text = render_summary(
            {
                "verdict": "pass",
                "claim_match_rate": 1.0,
                "counts": {"match": 1},
                "claims": [
                    {
                        "id": "C1",
                        "result": "match",
                        "url": "https://example.org/docs/example-source",
                        "checks": [{"kind": "quote", "result": "match"}],
                    }
                ],
            }
        )
        self.assertIn("| C1 | match |", text)


if __name__ == "__main__":
    unittest.main()
