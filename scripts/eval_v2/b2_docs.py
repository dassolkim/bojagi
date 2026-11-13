# ruff: noqa: RUF001
"""Find sentences in a Zenodo record's documentation that state a missing-value code (design 25 section 3.1 step 3).

`code_sentences(text)` yields (sentence, code) for sentences that hold exactly one candidate code and a missing-value
word. `scope_of(sentence, headers)` says which columns it names. Rules are regexes, not an LLM; the judgement that a
sentence documents a column is the author's text, and `accept` only checks that the code really occurs there.
"""

import html
import re

CODES = ("99999", "9999", "999", "99")
CODE_RE = re.compile(r"(?<![\w.,/])([-−–]?)(99999|9999|999|99)(?:\.0+)?(?![\w]|[.,]\d)")
MISS_RE = re.compile(
    r"missing|no[- ]?data|nodata|not (?:available|measured|recorded|determined|applicable|detected|sampled|analy[sz]ed)"
    r"|unavailable|fill[- ]?value|\bnull\b|\bNA\b|\bN/A\b|\bNaN\b|undetermined|not reported|no measurement|absent|void|\bgaps?\b|unreliable|invalid|bad data|no value|\bempty\b|impossible|sentinel|undefined|not applicable",
    re.I,
)
VERB_RE = re.compile(
    r"cod(?:e|ed|ing)|denot|indicat|represent|flag|mark|set to|replac|fill|label|assign|encod|shown as|reported as"
    r"|recorded as|stored as|means|=|equal|:|\bis\b|\bare\b|\bas\b|using|used|value of",
    re.I,
)
STOP = {
    "data",
    "date",
    "time",
    "year",
    "month",
    "day",
    "site",
    "name",
    "value",
    "values",
    "type",
    "code",
    "missing",
    "number",
    "na",
    "nan",
    "none",
    "null",
    "no",
    "all",
    "mean",
    "sample",
    "other",
    "not",
    "the",
    "and",
    "are",
    "is",
    "was",
    "were",
    "as",
    "in",
    "of",
    "for",
    "with",
    "from",
    "by",
    "on",
    "at",
    "to",
    "a",
    "an",
    "id",
    "n",
    "x",
    "y",
}
SPLIT_RE = re.compile(r"(?<=[.;!?])\s+(?=[A-Z0-9(\"'`\[])")


def to_text(raw: str) -> str:
    t = re.sub(r"(?i)<\s*(br|/p|/li|/tr|/div|/h\d)\s*/?>", "\n", raw or "")
    t = re.sub(r"(?i)<\s*(li|td|th)\b[^>]*>", " ", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", t)


def sentences(text: str) -> list[str]:
    out = []
    for line in to_text(text).split("\n"):
        line = line.strip()
        if not line:
            continue
        out += [s.strip() for s in SPLIT_RE.split(line) if s.strip()]
    return out


def codes_in(sentence: str) -> set[float]:
    return {float(("-" if m.group(1) else "") + m.group(2)) for m in CODE_RE.finditer(sentence)}


def code_sentences(text: str) -> list[tuple[str, float]]:
    out = []
    for s in sentences(text):
        if len(s) > 600 or not MISS_RE.search(s) or not VERB_RE.search(s):
            continue
        cs = codes_in(s)
        if len(cs) == 1:
            out.append((s, next(iter(cs))))
    return out


def scope_of(sentence: str, headers: list[str]) -> list[str]:
    """Headers named (exact case, whole token) in the sentence, ignoring generic words."""
    named = []
    for h in headers:
        hs = h.strip()
        if not hs or hs.lower() in STOP or (len(hs) < 3 and not re.search(r"[\d_]", hs)):
            continue
        if re.search(r"(?<![\w])" + re.escape(hs) + r"(?![\w])", sentence):
            named.append(h)
    return named
