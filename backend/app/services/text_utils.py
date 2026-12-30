"""Helpers that locate exact passages in a clause. Offsets always refer to the original text."""
import re

Span = tuple[int, int]

_SENTENCE_END = re.compile(
    r"(?<!\bInc\.)(?<!\bLtd\.)(?<!\bCo\.)(?<!\bNo\.)(?<=[.!?])\s+(?=[\"“(A-Z0-9])|\n+"
)
_NUMBERING = re.compile(r"\s*(?:\d+(?:\.\d+)+\.?|\([a-z]{1,3}\))\s+")
_QUOTE_VARIANTS = {"'": "['’‘]", "’": "['’‘]", "‘": "['’‘]", '"': '["“”]', "“": '["“”]', "”": '["“”]'}


def sentence_spans(text: str) -> list[Span]:
    """Sentence offsets, without leading sub-clause numbers such as '1.2'."""
    spans, start = [], 0
    for end, following in [(m.start(), m.end()) for m in _SENTENCE_END.finditer(text)] + [
        (len(text), len(text))
    ]:
        if numbering := _NUMBERING.match(text, start, end):
            start = numbering.end()
        if text[start:end].strip():
            spans.append((start, end))
        start = following
    return spans


def strip_numbering(text: str) -> str:
    """Removes a leading sub-clause number such as '4.1'."""
    match = _NUMBERING.match(text)
    return text[match.end() :] if match else text


def find_quote(text: str, quote: str) -> Span | None:
    """Locates a quote, tolerating only whitespace, quote-mark and dash differences."""
    words = quote.strip().strip("\"“”").split()
    if not words:
        return None

    def flexible(word: str) -> str:
        return "".join(
            _QUOTE_VARIANTS.get(ch) or ("[-‐‑–—]" if ch in "-‐‑–—" else re.escape(ch))
            for ch in word
        )

    match = re.search(r"\s+".join(flexible(w) for w in words), text)
    return match.span() if match else None


def passage(text: str, spans: list[Span]) -> str | None:
    """The contiguous run of whole sentences that covers every span."""
    if not spans:
        return None
    low, high = min(s for s, _ in spans), max(e for _, e in spans)
    touched = [(s, e) for s, e in sentence_spans(text) if s < high and e > low]
    if not touched:
        return None
    return text[touched[0][0] : touched[-1][1]].strip()
