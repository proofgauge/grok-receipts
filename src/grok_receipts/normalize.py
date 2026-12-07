"""Fixed normalization rules. Changing these changes results, so they are versioned."""

import re
import unicodedata

NORMALIZATION_VERSION = "1"

_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u300c": '"', "\u300d": '"', "\u300e": '"', "\u300f": '"',
}
_DASHES = {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-"}
_WS = re.compile(r"\s+")


def normalize_text(s: str) -> str:
    """NFKC, unify quotes and dashes, collapse whitespace, casefold."""
    s = unicodedata.normalize("NFKC", s)
    s = "".join(_QUOTES.get(c, _DASHES.get(c, c)) for c in s)
    s = s.replace("\u00a0", " ")
    s = _WS.sub(" ", s).strip()
    return s.casefold()


# A number token: optional sign, digits with optional thousands separators, optional decimals.
_NUM = re.compile(r"(?<![\w.])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.,])[-+]?\d+(?:\.\d+)?")


def parse_number(s: str):
    """Parse a number written like '1,000', '2.5', '7%'. Returns float or None."""
    s = unicodedata.normalize("NFKC", str(s)).strip().replace("%", "").replace("$", "")
    s = s.replace(",", "").replace("_", "")
    try:
        return float(s)
    except ValueError:
        return None


def numbers_in(text: str):
    """All numeric values that appear in text (after NFKC)."""
    t = unicodedata.normalize("NFKC", text)
    out = []
    for m in _NUM.finditer(t):
        v = parse_number(m.group(0))
        if v is not None:
            out.append(v)
    return out
