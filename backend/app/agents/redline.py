"""Agent 4: drafts replacement wording for supported violations."""
from pydantic import BaseModel

from app.schemas.workflow import Clause, Finding, Redline, Validation
from app.services.llm import invoke_structured
from app.services.text_utils import strip_numbering

PROMPT = """You are a contracts lawyer drafting redlines for Zycus, the customer.
For each item, rewrite only `passage` so that the clause satisfies `rule`.

Requirements:
- Your proposed_text replaces the passage exactly where it stands. The rest of the clause stays as it is,
  so the result must read correctly in place.
- Change as few words as possible and keep the commercial intent, defined terms and drafting style.
- Remove or rewrite every sentence in the passage that conflicts with the rule.
- The number of the first sub-clause sits just before the passage, so do not start with it. If the passage
  contains the numbers of later sub-clauses, keep those numbers and the line breaks.
- Do not add obligations, amounts, periods or remedies that the rule does not call for.
- Do not include headings, comments or placeholders in proposed_text.
- explanation: one or two sentences on what changed and why, naming the rule.
- assumptions: facts you relied on that the clause does not state. May be empty.
- legal_notes: points a lawyer should check. Keep to the one or two that matter.
- If `feedback` is present, your `previous_attempt` failed validation. Fix every point raised."""


class Draft(BaseModel):
    id: str
    proposed_text: str
    explanation: str
    assumptions: list[str]
    legal_notes: list[str]


class DraftOutput(BaseModel):
    drafts: list[Draft]


def run(
    findings: list[Finding],
    clauses: dict[str, Clause],
    previous: dict[str, tuple[Redline, Validation]] | None = None,
) -> list[Redline]:
    """Drafts one redline per finding. `previous` holds failed attempts to improve on."""
    previous = previous or {}
    items = []
    for finding in findings:
        # Safety gate: never draft without a violated rule and verified evidence.
        if finding.status != "non_compliant" or not finding.rule or not finding.evidence:
            continue
        item = {
            "id": finding.key,
            "rule": finding.rule.description,
            "violation": finding.explanation,
            "passage": finding.evidence,
            "full_clause": clauses[finding.clause_ref].text,
        }
        if finding.key in previous:
            redline, validation = previous[finding.key]
            item |= {"previous_attempt": redline.proposed_text, "feedback": validation.feedback}
        items.append(item)
    if not items:
        return []

    output = invoke_structured(DraftOutput, PROMPT, items)
    evidence = {f.key: f.evidence for f in findings}
    redlines = {}
    for draft in output.drafts:
        if draft.id in evidence and draft.proposed_text.strip():
            redlines[draft.id] = Redline(
                finding_key=draft.id,
                original_text=evidence[draft.id],
                # Passages start after their sub-clause number, so a repeated number is dropped.
                proposed_text=strip_numbering(draft.proposed_text.strip()),
                explanation=draft.explanation,
                assumptions=draft.assumptions,
                legal_notes=draft.legal_notes,
                retry_count=previous[draft.id][0].retry_count + 1 if draft.id in previous else 0,
            )
    return list(redlines.values())
