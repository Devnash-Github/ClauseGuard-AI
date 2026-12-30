"""Deterministic checks for playbook rules. No LLM involved.

Each check reads the clause text and returns an Evaluation, or None when the clause does not
contain wording the check understands. None never means "violation".
"""
import re
from dataclasses import dataclass, field

from app.schemas.workflow import ComplianceStatus
from app.services.text_utils import Span, sentence_spans

_UNITS = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split(), range(20)))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
_WORD = "|".join([*_TENS, *sorted(_UNITS, key=len, reverse=True)])
_NUMBER_WORDS = re.compile(rf"\b(?:{_WORD})(?:[- ](?:{_WORD}))?\b", re.IGNORECASE)

_VENDOR = r"vendor|supplier|service provider|provider|contractor|licensor"
_CUSTOMER = r"customer|client|zycus|buyer|licensee"
_PARTY = rf"\b({_VENDOR}|{_CUSTOMER})\b"


@dataclass
class Evaluation:
    status: ComplianceStatus
    explanation: str
    spans: list[Span] = field(default_factory=list)
    missing_information: str | None = None


def normalise_numbers(text: str) -> str:
    """'thirty (30) days' and 'thirty days' both become '30 days'."""
    def to_digits(match: re.Match) -> str:
        parts = re.split(r"[- ]", match[0].lower())
        return str(sum({**_UNITS, **_TENS}[p] for p in parts))

    text = re.sub(rf"\b(?:{_WORD})(?:[- ](?:{_WORD}))?\s*\((\d+)\)", r"\1", text, flags=re.IGNORECASE)
    return _NUMBER_WORDS.sub(to_digits, text)


def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", normalise_numbers(text)))


def _sentences(text: str, pattern: str) -> list[tuple[Span, str]]:
    """Sentences matching the pattern, with numbers normalised."""
    return [
        (span, normalise_numbers(text[span[0] : span[1]]))
        for span in sentence_spans(text)
        if re.search(pattern, text[span[0] : span[1]], re.IGNORECASE)
    ]


_DAYS = {"day": 1, "week": 7, "month": 30}


def _notice_days(sentence: str) -> list[int]:
    before = re.findall(
        r"(\d+)\s*(?:business |calendar )?(day|week|month)s?['’]?\s+(?:[\w-]+['’]?\s+){0,3}?"
        r"(?:notice|before|prior|in advance)", sentence, re.IGNORECASE)
    after = re.findall(
        r"notice (?:period )?of (?:at least |not less than |no less than )?(\d+)\s*"
        r"(?:business |calendar )?(day|week|month)", sentence, re.IGNORECASE)
    days = [int(n) * _DAYS[u.lower()] for n, u in [*before, *after]]
    if not days and re.search(r"immediate(ly)?|without (?:prior )?notice", sentence, re.IGNORECASE):
        days = [0]
    return days


def _threshold(
    matches: list[tuple[Span, list[int]]], passes, unit: str, subject: str, requirement: str
) -> Evaluation | None:
    """Compares the single value found in the clause. Conflicting values go to a human."""
    values = {v for _, found in matches for v in found}
    spans = [span for span, found in matches if found]
    if not values:
        return None
    if len(values) > 1 and len({passes(v) for v in values}) > 1:
        listed = ", ".join(str(v) for v in sorted(values))
        return Evaluation(
            "indeterminate", f"The clause gives several values for the {subject} ({listed} {unit}).",
            spans, "Which value applies must be confirmed by a reviewer.")
    ok = all(passes(v) for v in values)
    listed = " and ".join(str(v) for v in sorted(values))
    return Evaluation(
        "compliant" if ok else "non_compliant",
        f"The {subject} is {listed} {unit}, which {'meets' if ok else 'does not meet'} the "
        f"requirement of {requirement}.", spans)


def _liability(text: str, rule: dict) -> Evaluation | None:
    matches = []
    for span, sentence in _sentences(text, r"\bliab"):
        if re.search(r"exceed|limited to|\bcap(ped)?\b|maximum", sentence, re.IGNORECASE):
            found = re.findall(r"(\d+)[\s-]*(month|year)", sentence, re.IGNORECASE)
            matches.append((span, [int(n) * (12 if u.lower() == "year" else 1) for n, u in found]))
    return _threshold(matches, lambda v: v <= rule["value"], "months of fees", "liability cap",
                      f"no more than {rule['value']} months of fees")


def _termination(text: str, rule: dict) -> Evaluation | None:
    pattern = r"\bconvenience\b|without cause|for any reason|for no reason"
    matches = [(span, _notice_days(s)) for span, s in _sentences(text, pattern)
               if re.search(r"terminat|cancel", s, re.IGNORECASE)]
    return _threshold(matches, lambda v: v >= rule["value"], "days",
                      "notice for termination for convenience", f"at least {rule['value']} days")


def _renewal(text: str, rule: dict) -> Evaluation | None:
    matches = [(span, _notice_days(s)) for span, s in _sentences(text, r"renew")]
    result = _threshold(matches, lambda v: v >= rule["value"], "days", "non-renewal notice",
                        f"at least {rule['value']} days")
    if rule.get("no_penalty"):
        penalties = [
            span for span, s in _sentences(text, r"renew|cancel")
            if re.search(r"(subject to|incur|pay|liable for)\b[^.]*\b(penalt|(cancellation|termination) (fee|charge))",
                         s, re.IGNORECASE)
            and not re.search(r"without|\bno\b|\bnot\b", s, re.IGNORECASE)
        ]
        if penalties:
            spans = penalties + (result.spans if result else [])
            return Evaluation("non_compliant", "The clause applies a penalty to cancellation.", spans)
    return result


def _payment(text: str, rule: dict) -> Evaluation | None:
    matches = []
    for span, s in _sentences(text, r"\b(pay|payable|paid|payment|due|invoices?)\b"):
        found = re.findall(r"\bnet[\s-]*(\d+)\b", s, re.IGNORECASE)
        if re.search(r"\b(pay|payable|paid|payment|due)\b", s, re.IGNORECASE):
            found += re.findall(r"(?:within|in) (\d+) (?:calendar )?days", s, re.IGNORECASE)
            found += re.findall(r"(\d+) (?:calendar )?days (?:of|after|from) (?:the )?(?:receipt|invoice|date)",
                                s, re.IGNORECASE)
        if not found and re.search(r"(due|payable) (immediately|(up)?on receipt)", s, re.IGNORECASE):
            found = [0]
        matches.append((span, [int(n) for n in found]))
    return _threshold(matches, lambda v: v >= rule["value"], "days", "payment term",
                      f"Net {rule['value']} or longer")


def _is_vendor(party: str) -> bool:
    return re.fullmatch(_VENDOR, party, re.IGNORECASE) is not None


def _data_ownership(text: str, rule: dict) -> Evaluation | None:
    vendor, customer = [], []
    for span, s in _sentences(text, r"\bdata\b"):
        owner = re.search(
            rf"(?:property of|owned (?:exclusively |solely )?by|belongs? (?:exclusively |solely )?to|vests? in)"
            rf"\s+(?:the )?{_PARTY}", s, re.IGNORECASE
        ) or re.search(
            rf"{_PARTY}\s+(?:shall |will )?(?:exclusively |solely )?(?:owns?|retains? (?:all )?(?:right|title|ownership))\b"
            rf"[^.]*\bdata\b", s, re.IGNORECASE)
        if owner and not re.search(r"\bnot\b[^.]{0,30}(property|own)", s, re.IGNORECASE):
            (vendor if _is_vendor(owner[1]) else customer).append(span)
    if vendor:
        return Evaluation("non_compliant", "The clause gives the vendor ownership of data that must "
                          "remain with Zycus or the applicable customer.", vendor)
    if customer:
        return Evaluation("compliant", "Data ownership remains with the customer.", customer)
    return None


def _indemnity(text: str, rule: dict) -> Evaluation | None:
    givers, spans = set(), []
    for span, s in _sentences(text, r"indemnif"):
        if re.search(r"\b(each|both|either) part(y|ies)\b|\bmutual(ly)?\b(?! agreed)", s, re.IGNORECASE):
            return Evaluation("compliant", "The indemnification obligation applies to both parties.", [span])
        for m in re.finditer(rf"{_PARTY}\s+(?:shall|will|agrees to|must)\s+([^.;]{{0,60}}?)indemnif", s, re.IGNORECASE):
            spans.append(span)
            if not re.search(r"\b(no|not)\b", m[2], re.IGNORECASE):
                givers.add(_is_vendor(m[1]))
    if not givers:
        return None
    if len(givers) == 2:
        return Evaluation("compliant", "Both parties give an indemnity.", spans)
    giver, other = ("vendor", "customer") if True in givers else ("customer", "vendor")
    return Evaluation("non_compliant", f"Only the {giver} gives an indemnity. The {other} gives none, "
                      "so the obligation is not mutual.", spans)


def _jurisdiction(text: str, rule: dict) -> Evaluation | None:
    found = _sentences(text, r"governed by|governing law|jurisdiction|\bvenue\b|\bcourts\b")
    if not found:
        return None
    spans = [span for span, _ in found]
    approved = [a for a in rule.get("approved", [])
                if all(re.search(rf"\b{re.escape(a)}\b", s, re.IGNORECASE) for _, s in found)]
    if approved:
        return Evaluation("compliant", f"The clause uses an approved jurisdiction ({approved[0]}).", spans)
    vendor_home = any(re.search(rf"\b(?:{_VENDOR})\b", s, re.IGNORECASE) for _, s in found)
    detail = ("The clause points to the vendor's home jurisdiction, which must not be accepted automatically."
              if vendor_home else "The clause names a jurisdiction that is not on an approved list.")
    return Evaluation(
        "indeterminate", detail, spans,
        "The approved jurisdiction policy is not in the playbook"
        + (", and the clause does not say where the vendor is headquartered." if vendor_home else ".")
        + " Legal must decide.")


def damages_exclusion(text: str) -> list[Span]:
    """Sentences that exclude consequential or indirect damages. No playbook rule covers these."""
    return [
        span for span, s in _sentences(text, r"\b(consequential|indirect)\b[^.]*\b(damages|loss(es)?)\b")
        if re.search(r"\b(no|not|neither|exclud\w*|disclaim\w*)\b", s, re.IGNORECASE)
    ]


_CHECKS = {
    "max_liability_months": _liability,
    "min_convenience_notice_days": _termination,
    "min_renewal_notice_days": _renewal,
    "min_payment_days": _payment,
    "customer_owns_data": _data_ownership,
    "mutual_indemnity": _indemnity,
    "approved_jurisdiction": _jurisdiction,
}
# Objective comparisons. The LLM cannot overrule these.
NUMERIC_CHECKS = {"max_liability_months", "min_convenience_notice_days", "min_renewal_notice_days",
                  "min_payment_days"}


def evaluate(condition: dict, text: str) -> Evaluation | None:
    check = _CHECKS.get(condition.get("type"))
    return check(text, condition) if check else None
