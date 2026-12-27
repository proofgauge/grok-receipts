"""Fixed normalization rules. Changing these changes results, so they are versioned."""

import re
import unicodedata
from bisect import bisect_left, bisect_right
from decimal import Decimal
from functools import cached_property

NORMALIZATION_VERSION = "3"

_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u300c": '"', "\u300d": '"', "\u300e": '"', "\u300f": '"',
}
_DASHES = {"\u2010": "-", "\u2011": "-", "\u2212": "-"}
_PROSE_DASH = re.compile(r"[‒–—](?! ?(?:\d|\.\d|[$€£¥]))")
_SCRIPT_SIGNS = "⁺⁻₊₋"
_WS = re.compile(r"\s+")


def _nfkc(text):
    """Keep non-decimal numerals and raised/lowered signs out of decimal runs."""
    if text.isascii():
        return text
    parts = []
    start = 0
    for i, char in enumerate(text):
        # Whole-string NFKC would turn 10⁶ into 106 and a footnote into a digit.
        if unicodedata.category(char) == "No" or char in _SCRIPT_SIGNS:
            parts.append(unicodedata.normalize("NFKC", text[start:i]))
            parts.append(char)
            start = i + 1
    parts.append(unicodedata.normalize("NFKC", text[start:]))
    return "".join(parts)


def normalize_text(s: str) -> str:
    """Fold compatible text without manufacturing amounts or minus signs."""
    s = _nfkc(s)
    s = "".join(_QUOTES.get(c, _DASHES.get(c, c)) for c in s)
    s = s.replace("\u00a0", " ")
    s = _WS.sub(" ", s).strip()
    return _PROSE_DASH.sub("-", s).casefold()


# Scan whole candidates first, *including* malformed groups and exponents.
# Otherwise 1,20,0 or 1e-5 could silently supply evidence for a smaller token.
_PREFIX = r"(?:[+‒–—-] ?)?(?:[$€£¥] ?(?:[+‒–—-] ?)?)?"
_CANDIDATE = re.compile(
    _PREFIX + r"(?:\d+|\.\d+)(?:[.,_]\d+| \d{3}(?!\d)| ?[-+/:⁄‒–—] ?\d+)*"
    r"(?:e[+-]?\d+)?(?: ?[%円])?"
)
_QUANTITY = re.compile(
    r"(?P<sign>[+-]?) ?(?:(?P<currency>[$€£¥]) ?(?P<after>[+-]?) ?)?"
    r"(?P<amount>(?:\d{1,3}(?P<sep>[, ])\d{3}(?:(?P=sep)\d{3})*|\d+)(?:\.\d+)?|\.\d+)"
    r"(?: ?(?P<suffix>[%円]))?"
)


def _quantity(token):
    match = _QUANTITY.fullmatch(token)
    if not match or (match["currency"] and match["suffix"]) or (match["sign"] and match["after"]):
        return None
    digits = match["amount"].replace(",", "").replace(" ", "")
    sign = match["sign"] or match["after"] or ""
    return Decimal(sign + digits), match["currency"] or match["suffix"] or ""


def parse_quantity(value):
    """Exact value and unit marker. Percentages are in percentage points."""
    return _quantity(normalize_text(str(value)))


def parse_number(s):
    """The Decimal magnitude with sign, or None for an unsupported format."""
    quantity = parse_quantity(s)
    return quantity[0] if quantity is not None else None


def _word(c):
    # Leave Japanese/Chinese text searchable without space-based segmentation.
    return (c.isalnum() or c == "_" or c in _SCRIPT_SIGNS) and not (
        "\u3040" <= c <= "\u30ff" or "\u3400" <= c <= "\u9fff"
    )


def _inside_word(text, pos):
    if pos <= 0 or pos >= len(text):
        return False
    if _word(text[pos - 1]) and _word(text[pos]):
        return True
    # "can" in "can't" and "refundable" in "non-refundable" reverse the meaning.
    for i in (pos - 1, pos):
        if 0 < i < len(text) - 1 and text[i] in "-'" and _word(text[i - 1]) and _word(text[i + 1]):
            return True
    return False


class SourceText:
    """A normalized source. All offsets and numeric evidence refer to this text."""

    def __init__(self, raw):
        self.text = normalize_text(raw)
        self.starts = []
        self.ends = []
        self.quantities = {}
        for match in _CANDIDATE.finditer(self.text):
            start, end = match.span()
            i = len(self.starts)
            self.starts.append(start)
            self.ends.append(end)
            quantity = _quantity(match[0])
            if quantity is None or _inside_word(self.text, start) or _inside_word(self.text, end):
                continue
            # Reject unsupported sign or unit combinations instead of dropping them.
            if start and self.text[start - 1] in "+-.$€£¥%":
                continue
            if end < len(self.text) and self.text[end] in "$€£¥%":
                continue
            self.quantities[i] = quantity

    def _cuts_token(self, pos):
        i = bisect_right(self.starts, pos) - 1
        return i >= 0 and self.starts[i] < pos < self.ends[i]

    def quote_span(self, quote):
        """First complete occurrence of the normalized quote, skipping partial hits."""
        start = self.text.find(quote)
        while start != -1:
            end = start + len(quote)
            if not any(self._cuts_token(i) or _inside_word(self.text, i) for i in (start, end)):
                return start, end
            start = self.text.find(quote, start + 1)
        return None

    @cached_property
    def _page_evidence(self):
        return self.evidence((0, len(self.text)))

    def evidence(self, span=None):
        """First source occurrence of each quantity wholly inside the selected span."""
        if span is None:
            return self._page_evidence
        found = {}
        first = bisect_left(self.starts, span[0])
        last = bisect_right(self.ends, span[1])
        for i in range(first, last):
            if i in self.quantities:
                found.setdefault(self.quantities[i], [self.starts[i], self.ends[i]])
        return found


def numbers_in(text: str):
    """Signed Decimal values from complete source tokens, in document order."""
    return [quantity[0] for quantity in SourceText(text).quantities.values()]
