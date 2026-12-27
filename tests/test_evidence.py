"""Regression coverage with synthetic, local source files only."""

import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from grok_receipts.cli import main
from grok_receipts.normalize import SourceText, normalize_text, numbers_in, parse_number
from grok_receipts.render import to_markdown, write_outputs
from grok_receipts.verify import InputError, verify


def claim(cid="C1", **fields):
    return {"id": cid, "tier": "primary", "source": "S1", **fields}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.source = self.base / "text.txt"
        self.sources = self.base / "sources.json"
        self.claims = self.base / "claims.json"
        self.out = self.base / "receipts"
        self.manifest({"id": "S1", "path": "text.txt"})

    def manifest(self, *entries):
        self.sources.write_text(json.dumps({"sources": entries}), encoding="utf-8")

    def ledger(self, text, *claims):
        self.source.write_text(text, encoding="utf-8")
        self.claims.write_text(json.dumps({"claims": claims}), encoding="utf-8")
        return verify(self.claims, self.sources)

    def check(self, text, **fields):
        return self.ledger(text, claim(**fields))["claims"][0]

    def test_reject_partial_words_and_quantities(self):
        for text, quote in (
            ("disabled", "able"), ("unapproved", "approved"), ("hardware", "hard"),
            ("can't", "can"), ("non-refundable", "refundable"), ("2026-12-07", "-12"),
            ("17%", "7%"), ("400", "40"), ("−5", "5"), ("+ 5", "5"),
            ("$7.25", "7.25"), ("$7.25", "$7"), ("1,000", "1"), ("1,000", "000"),
            ("3.14", "14"), (".75", "75"), ("7 %", "7"), ("５００円", "500"),
            ("Save 17%", "Save 1"), ("v2.5", "2.5"), ("1e-3", "-3"),
            ("1 000", "1"), ("$-7", "-7"),
        ):
            with self.subTest(text=text, quote=quote):
                result = self.check(text, quote=quote)
                self.assertEqual(result["result"], "mismatch")
                self.assertNotIn("span", result["checks"][0])

    def test_reject_empty_quotes_without_page_fallback(self):
        for quote in ("", " \n\t ", " --- ", "..."):
            with self.subTest(quote=quote):
                result = self.check("7% ... ---", quote=quote, numbers=["7%"])
                self.assertEqual(result["result"], "unverifiable")
                self.assertEqual(result["checks"][1]["scope"], "quote")
                self.assertNotIn("span", result["checks"][1])

    def test_skip_partial_occurrence_and_record_source_offsets(self):
        text = "１７％ then ７％. ５％ elsewhere."
        result = self.check(text, quote="7%", numbers=["7%", "5%"])
        first, second, third = result["checks"]
        self.assertEqual(first["span"], [9, 11])
        self.assertEqual(second["span"], first["span"])
        self.assertEqual(third["result"], "mismatch")
        self.assertNotIn("span", third)
        self.assertEqual(result["result"], "mismatch")

    def test_uses_source_evidence_after_casefold_and_whitespace_normalization(self):
        text = "Straße\n  「割引は７％」 料金は１，２５０円です。"
        quote = '"割引は7%" 料金は1,250円'
        result = self.check(text, quote=quote, numbers=["7.0%", "1250円"])
        self.assertEqual(result["result"], "match")
        for check, spelling in zip(result["checks"], [quote, "7%", "1,250円"]):
            lo, hi = check["span"]
            self.assertEqual(normalize_text(text)[lo:hi], spelling)

    def test_missing_quote_prevents_matching_page_number(self):
        result = self.check("Total 7%.", quote="Total 8%.", numbers=["7%", "8%"])
        self.assertEqual([c["result"] for c in result["checks"]], ["mismatch"] * 3)

    def test_raised_digits_never_extend_an_amount_or_exponent(self):
        for source, flattened, prefix in (
            ("$500¹", "$5001", "$500"), ("10⁶", "106", "10"),
            ("10⁻⁶", "10-6", "10"), ("2₃", "23", "2"), ("1½", "11⁄2", "1"),
        ):
            with self.subTest(source=source):
                self.assertEqual(self.check(source, quote=flattened)["result"], "mismatch")
                self.assertEqual(self.check(flattened, quote=source)["result"], "mismatch")
                self.assertEqual(self.check(source, quote=prefix)["result"], "mismatch")
                self.assertEqual(self.check(source, quote=source)["result"], "match")
                self.assertEqual(numbers_in(source), [])
                self.assertIsNone(parse_number(source))

    def test_numeric_footnote_cannot_supply_page_or_quote_evidence(self):
        wrong = "Revenue is $5001."
        text = "Revenue is $500¹."
        for quote in ({}, {"quote": text}, {"quote": wrong}):
            with self.subTest(quote=quote):
                result = self.check(text, numbers=["$5001"], **quote)
                self.assertEqual(result["checks"][-1]["result"], "mismatch")
        self.assertEqual(self.check(wrong, numbers=["$500¹"])["result"], "unverifiable")

    def test_distinguish_punctuation_from_minus_and_keep_unicode_offsets(self):
        for dash in "‒–—":
            text = f"Revenue {dash} $125."
            self.assertEqual(self.check(text, quote="Revenue - $125.")["result"], "mismatch")
            self.assertEqual(self.check(text, numbers=["-$125"])["result"], "mismatch")
            self.assertEqual(numbers_in(f"12 {dash} 14"), [])
        text = "１０⁶ then Ｓｔｒａße — fee −＄１２５."
        ledger = self.ledger(text, claim(quote="Strasse - fee -$125.", numbers=["-$125"]))
        self.assertEqual(ledger["normalization_version"], "3")
        result = ledger["claims"][0]
        self.assertEqual(result["result"], "match")
        lo, hi = result["checks"][1]["span"]
        self.assertEqual(normalize_text(text)[lo:hi], "-$125")

    def test_units_and_signs_survive_page_and_quote_matching(self):
        for text, expected, incorrect in (
            ("−７ ％", "-7%", ["7%", "-7", 7]),
            ("$-7.00", "-$7", ["$7", -7, "-€7"]),
            ("￥９９", "¥99.0", ["99円", 99, "£99"]),
            ("1 000", 1000, ["1,000%", 1, 0]),
            ("7", "7.00", ["7%", "$7", "-7"]),
        ):
            for quote in ({}, {"quote": text}):
                with self.subTest(text=text, quote=quote):
                    result = self.check(text, numbers=[expected] + incorrect, **quote)
                    values = [c["result"] for c in result["checks"] if c["kind"] == "number"]
                    self.assertEqual(values, ["match"] + ["mismatch"] * len(incorrect))

    def test_exact_large_integers(self):
        text = "123456789012345678901234567890123456789"
        result = self.check(text, numbers=[int(text), int(text) + 1])
        self.assertEqual([c["result"] for c in result["checks"]], ["match", "mismatch"])
        self.assertEqual(parse_number("−" + text), Decimal("-" + text))

    def test_decimal_json_literals_keep_their_spelling(self):
        self.source.write_text("0.1234567890123456789 0.0000001", encoding="utf-8")
        self.claims.write_text(
            '{"claims":[{"id":"c","source":"S1","tier":"primary",'
            '"numbers":[0.1234567890123456789,0.1234567890123456788,0.0000001]}]}',
            encoding="utf-8-sig",
        )
        ledger = json.loads(json.dumps(verify(self.claims, self.sources)))
        checks = ledger["claims"][0]["checks"]
        self.assertEqual([c["result"] for c in checks], ["match", "mismatch", "match"])
        self.assertEqual(checks[0]["value"], "0.1234567890123456789")

    def test_unsupported_numbers_provide_no_evidence(self):
        for token in ("1,20,0", "1.2.3", "7%%", "1_000", "1e-3", "NaN", "Infinity", "$4%", "--7"):
            with self.subTest(token=token):
                self.assertIsNone(parse_number(token))
                self.assertEqual(numbers_in(token), [])
                self.assertEqual(self.check("1200", numbers=[token])["result"], "unverifiable")
        self.assertEqual(numbers_in("v123 abc4 57kg 1,00 2026-12-07 1/2 20:15 7 - 9"), [])

    def test_repeated_claims_share_one_decoded_snapshot(self):
        with patch("grok_receipts.verify.SourceText", wraps=SourceText) as constructor:
            self.ledger("7%", claim("A", numbers=["7%"]), claim("B", quote="7%"))
            constructor.assert_called_once_with("7%")

    def test_duplicate_keys_and_wrong_types_are_input_errors(self):
        for doc in (
            "[]", "{}", '{"claims":[]}', '{"claims":[null]}', '{"claims":[], "claims":[]}',
            '{"claims":[{"id":"C","status":"not_found","quote":"hidden"}]}',
            '{"claims":[{"id":"C","status":"not_found","score":NaN}]}',
            r'{"claims":[{"id":"C","status":"not_found","note":"\ud800"}]}',
            '{"claims":[{"id":null}]}', '{"claims":[{"id":"   "}]}',
        ):
            with self.subTest(doc=doc), self.assertRaises(InputError):
                self.claims.write_text(doc, encoding="utf-8")
                verify(self.claims, self.sources)
        for fields in ({"numbers": "12"}, {"numbers": [True]}, {"numbers": [None]},
                       {"quote": 12}, {"source": []}, {"numbers": {"1": "2"}}):
            with self.subTest(fields=fields), self.assertRaises(InputError):
                self.ledger("1 2", claim(**fields))

    def test_unanswered_requirement_only_still_needs_fix(self):
        self.claims.write_text('{"claims":[],"requirements":[{"id":"q"}]}', encoding="utf-8")
        self.assertEqual(verify(self.claims, self.sources)["verdict"], "needs_fix")

    def test_cli_has_actionable_input_errors(self):
        for doc in (b"\xff", b'{"claims": "wrong"}', b"{"):
            self.claims.write_bytes(doc)
            stderr = StringIO()
            with redirect_stderr(stderr):
                code = main(["verify", "--claims", str(self.claims), "--sources", str(self.sources),
                             "--out", str(self.out)])
            self.assertEqual(code, 3)
            self.assertIn("input error", stderr.getvalue())
            self.assertFalse(self.out.exists())

    def test_invalid_source_encoding_is_reported(self):
        self.ledger("docs", claim(quote="docs"))
        self.source.write_bytes(b"\xff")
        ledger = verify(self.claims, self.sources)
        self.assertEqual(ledger["claims"][0]["result"], "unverifiable")
        self.assertIn("UTF-8", ledger["claims"][0]["note"])

    def test_path_validation_applies_to_entire_manifest(self):
        for path in ("../text.txt", "/text.txt", "C:\\text.txt", "ledger.json", "."):
            self.manifest({"id": "S1", "path": "text.txt"}, {"id": "unused", "path": path})
            with self.subTest(path=path), self.assertRaises(InputError):
                self.ledger("example", claim(quote="example"))

    def test_archive_contains_only_verified_files_and_replays(self):
        self.manifest(
            {"id": "S1", "path": "a/text.txt"}, {"id": "S2", "path": "b/text.txt"},
            {"id": "unused", "path": "text.txt", "verified_sha256": "ignored"},
            {"id": "S3", "path": "old.txt", "http_status": 404},
        )
        for folder in ["a", "b"]:
            (self.base / folder).mkdir()
            (self.base / folder / "text.txt").write_text(folder, encoding="utf-8")
        (self.base / "old.txt").write_text("stale", encoding="utf-8")
        ledger = self.ledger("unused", claim("A", quote="a"), claim("B", source="S2", quote="b"),
                             claim("C", source="S3", quote="stale"))
        archive = write_outputs(ledger, self.out, self.claims, self.sources)
        replay = self.base / "replay"
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(sorted(n for n in z.namelist() if n.endswith(".txt")), ["a/text.txt", "b/text.txt"])
            z.extractall(replay)
        self.assertEqual(verify(replay / "claims.json", replay / "sources.json"), ledger)

    def test_locked_zip_restores_both_previous_ledgers(self):
        previous = self.ledger("before", claim(quote="before"))
        archive = write_outputs(previous, self.out, self.claims, self.sources)
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        updated = self.ledger("after", claim(quote="after"))
        replace = Path.replace

        def locked(path, destination):
            if destination == archive:
                raise PermissionError("in use")
            return replace(path, destination)

        with patch.object(Path, "replace", locked), self.assertRaises(PermissionError):
            write_outputs(updated, self.out, self.claims, self.sources)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.out.iterdir()})

    def test_input_must_not_become_an_output(self):
        self.out.mkdir()
        self.claims = self.out / "ledger.json"
        ledger = self.ledger("source", claim(quote="source"))
        original = self.claims.read_bytes()
        with self.assertRaisesRegex(InputError, "replace an input"):
            write_outputs(ledger, self.out, self.claims, self.sources)
        self.assertEqual(original, self.claims.read_bytes())
        self.assertEqual([self.claims], list(self.out.iterdir()))

    def test_archive_members_must_be_portable(self):
        ledger = self.ledger("source", claim(quote="source"))
        for name in ("Text.txt", "text.TXT/part"):
            with self.subTest(name=name), patch(
                "grok_receipts.render._source_files",
                return_value=[("text.txt", b"source"), (name, b"source")],
            ), self.assertRaisesRegex(InputError, "Conflicting receipt"):
                write_outputs(ledger, self.out, self.claims, self.sources)
            self.assertFalse(list(self.out.iterdir()))

    def test_changed_source_does_not_replace_previous_archive(self):
        ledger = self.ledger("before", claim(quote="before"))
        archive = write_outputs(ledger, self.out, self.claims, self.sources)
        before = archive.read_bytes()
        self.source.write_text("after", encoding="utf-8")
        with self.assertRaises(InputError):
            write_outputs(ledger, self.out, self.claims, self.sources)
        self.assertEqual(archive.read_bytes(), before)

    def test_changed_inputs_prevent_inconsistent_handoff(self):
        for path in (self.claims, self.sources):
            ledger = self.ledger("example", claim(quote="example"))
            path.write_text("{}", encoding="utf-8")
            with self.subTest(path=path), self.assertRaises(InputError):
                write_outputs(ledger, self.out, self.claims, self.sources)
            self.assertFalse((self.out / "receipts.zip").exists())

    def test_markdown_keeps_multiline_checks_in_one_row(self):
        quote = "A | B\nand 7%"
        report = to_markdown(self.ledger(quote, claim("C|1", quote=quote, numbers=["7%"])))
        self.assertIn(r"C\|1", report)
        self.assertIn(r"A \| B and 7%", report)
        self.assertIn("number(quote) 7% → match @", report)
