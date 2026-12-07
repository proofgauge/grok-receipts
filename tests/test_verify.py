import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from grok_receipts.normalize import normalize_text, numbers_in, parse_number
from grok_receipts.render import write_outputs
from grok_receipts.verify import InputError, verify

DATA = Path(__file__).parent / "data"


def claims_doc(claims, reqs=None):
    return {"report_id": "t", "requirements": reqs or [{"id": "R1", "question": "q"}], "claims": claims}


class Base(unittest.TestCase):
    def run_claims(self, claims, reqs=None):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(DATA, tmp / "d")
        p = tmp / "d" / "claims.json"
        p.write_text(json.dumps(claims_doc(claims, reqs)))
        return verify(p, tmp / "d" / "sources.json"), tmp


class NormalizeTests(unittest.TestCase):
    def test_quotes_width_space_case(self):
        self.assertEqual(normalize_text("“Smart   quotes”\nＡＢＣ"), '"smart quotes" abc')

    def test_numbers(self):
        self.assertEqual(parse_number("1,000"), 1000.0)
        self.assertEqual(parse_number("7%"), 7.0)
        self.assertIn(1000.0, numbers_in("has 1,000 items"))
        self.assertIn(123.0, numbers_in("ＡＢＣ １２３"))


class VerifyTests(Base):
    def test_all_match_passes(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary",
                                   "quote": "The plan includes 1,000 requests per day and a 7% discount.", "numbers": ["1,000", "7%"]}])
        self.assertEqual(led["verdict"], "pass")
        self.assertEqual(led["claims"][0]["result"], "match")
        self.assertEqual(led["claim_match_rate"], 1.0)

    def test_normalized_quote_matches(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary",
                                   "quote": '"smart quotes" and FULL-WIDTH abc'}])
        self.assertEqual(led["claims"][0]["result"], "match")

    def test_wrong_quote_fails_whole_report(self):
        led, _ = self.run_claims([
            {"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "quote": "Routines can run on a schedule."},
            {"id": "C2", "requirement": "R1", "source": "S1", "tier": "primary", "quote": "Routines never cost usage."}])
        self.assertEqual(led["verdict"], "needs_fix")
        self.assertEqual([c["result"] for c in led["claims"]], ["match", "mismatch"])
        self.assertEqual(led["claim_match_rate"], 0.5)

    def test_wrong_number(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "numbers": ["2,000"]}])
        self.assertEqual(led["claims"][0]["result"], "mismatch")

    def test_number_must_be_inside_quote(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary",
                                   "quote": "A test run performs real work.", "numbers": ["7%"]}])
        self.assertEqual(led["claims"][0]["result"], "mismatch")
        self.assertEqual(led["claims"][0]["checks"][1]["scope"], "quote")

    def test_page_wide_number_scope_recorded(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "numbers": ["7%"]}])
        self.assertEqual(led["claims"][0]["checks"][0]["scope"], "page")
        self.assertEqual(led["claims"][0]["result"], "match")

    def test_no_checkable_content_is_unverifiable(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "statement": "x"}])
        self.assertEqual(led["claims"][0]["result"], "unverifiable")
        self.assertEqual(led["verdict"], "needs_fix")

    def test_unreachable_source(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S2", "tier": "primary", "quote": "x"}])
        self.assertEqual(led["claims"][0]["result"], "unreachable")

    def test_not_found_counts_as_answer(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "status": "not_found"}])
        self.assertEqual(led["verdict"], "pass")
        self.assertIn("answered_as_not_found", led["requirements"][0]["labels"])
        self.assertIsNone(led["claim_match_rate"])

    def test_unanswered_requirement_fails(self):
        led, _ = self.run_claims(
            [{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "quote": "A test run performs real work."}],
            reqs=[{"id": "R1", "question": "a"}, {"id": "R2", "question": "b"}])
        self.assertEqual(led["verdict"], "needs_fix")
        self.assertIn("requirement R2: no answer (not even 'not found')", led["problems"])

    def test_secondary_only_label(self):
        led, _ = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "secondary",
                                   "quote": "A test run performs real work."}])
        self.assertIn("no_primary_source", led["requirements"][0]["labels"])

    def test_tampered_source(self):
        led, tmp = self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "quote": "x"}])
        (tmp / "d" / "sources" / "S1.txt").write_text("changed")
        led2 = verify(tmp / "d" / "claims.json", tmp / "d" / "sources.json")
        self.assertEqual(led2["claims"][0]["result"], "unverifiable")

    def test_bad_input_rejected(self):
        with self.assertRaises(InputError):
            self.run_claims([{"id": "C1", "requirement": "R1", "source": "NOPE", "tier": "primary"}])
        with self.assertRaises(InputError):
            self.run_claims([{"id": "C1", "requirement": "R1", "source": "S1", "tier": "rumor"}])

    def test_deterministic_outputs(self):
        claims = [{"id": "C1", "requirement": "R1", "source": "S1", "tier": "primary", "quote": "A test run performs real work."}]
        led, tmp = self.run_claims(claims)
        a = write_outputs(led, tmp / "o1", tmp / "d" / "claims.json", tmp / "d" / "sources.json").read_bytes()
        led2 = verify(tmp / "d" / "claims.json", tmp / "d" / "sources.json")
        b = write_outputs(led2, tmp / "o2", tmp / "d" / "claims.json", tmp / "d" / "sources.json").read_bytes()
        self.assertEqual(a, b)
        names = zipfile.ZipFile(tmp / "o1" / "receipts.zip").namelist()
        self.assertIn("ledger.md", names)
        self.assertIn("sources/S1.txt", names)


if __name__ == "__main__":
    unittest.main()
