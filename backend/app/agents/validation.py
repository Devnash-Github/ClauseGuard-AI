"""Agent 5: checks redlines independently, using a different model from the one that drafted them.

Re-running the deterministic rule check on the revised clause can fail a redline on its own.
"""
from pydantic import BaseModel

from app.schemas.workflow import Clause, Finding, Redline, Validation
from app.services.llm import LLMError, invoke_structured
from app.services.rule_evaluator import evaluate, numbers_in

PROMPT = """You independently check proposed contract changes. You did not write them. Be strict but fair.
For each item, `original` was replaced by `replacement`. `revised_clause` is the whole clause after the change,
including the parts that were not touched. Answer:
- satisfies_rule: does `revised_clause` satisfy `rule`?
- addresses_violation: does the change fix the described `violation`?
- no_unsupported_obligations: true if it adds no obligation, amount or remedy beyond what the rule needs.
- preserves_other_terms: true if terms in `original` that are unrelated to the violation are still in
  `revised_clause`. Removing or rewriting wording that conflicts with the rule is expected.
- grounded: true if the wording follows from the original clause and the rule.
Judge only the difference between `original` and `replacement`. Never object to untouched parts of the clause.
If `written_by` is "reviewer", a person chose the wording: terms more favourable to the customer than the rule
requires, such as a longer payment period, are acceptable.
- certain: false only if you cannot decide from the information given.
- feedback: if any answer is false, say exactly what to fix. Otherwise one short sentence."""

LLM_CHECKS = (
    "satisfies_rule",
    "addresses_violation",
    "no_unsupported_obligations",
    "preserves_other_terms",
    "grounded",
)


class Review(BaseModel):
    id: str
    satisfies_rule: bool
    addresses_violation: bool
    no_unsupported_obligations: bool
    preserves_other_terms: bool
    grounded: bool
    certain: bool
    feedback: str


class ReviewOutput(BaseModel):
    reviews: list[Review]


def _revised(clause: Clause, redline: Redline) -> str:
    return clause.text.replace(redline.original_text, redline.proposed_text, 1)


def _automatic_checks(
    finding: Finding, clause: Clause, redline: Redline, by_reviewer: bool
) -> dict[str, bool | None]:
    result = evaluate(finding.rule.condition, _revised(clause, redline))
    allowed = numbers_in(clause.text) | numbers_in(finding.rule.description)
    return {
        "rule_check": None if result is None else result.status == "compliant",
        # Guards against invented figures. A reviewer may choose their own.
        "no_new_numbers": None if by_reviewer else numbers_in(redline.proposed_text) <= allowed,
        "text_changed": redline.proposed_text != redline.original_text,
    }


AUTOMATIC_FEEDBACK = {
    "rule_check": "The revised clause still fails the automated check for this rule.",
    "no_new_numbers": "The replacement introduces a number that is in neither the clause nor the rule.",
    "text_changed": "The replacement is identical to the original text.",
}


def run(
    items: list[tuple[Finding, Clause, Redline]],
    attempts: dict[str, int] | None = None,
    by_reviewer: bool = False,
) -> list[Validation]:
    """Validates each redline. If the LLM is unavailable, the result is at best inconclusive."""
    if not items:
        return []
    attempts = attempts or {}
    reviews: dict[str, Review] = {}
    llm_problem = "The validation model returned no answer for this redline."
    try:
        output = invoke_structured(
            ReviewOutput,
            PROMPT,
            [
                {
                    "id": f.key,
                    "rule": f.rule.description,
                    "violation": f.explanation,
                    "original": r.original_text,
                    "replacement": r.proposed_text,
                    "revised_clause": _revised(c, r),
                    "written_by": "reviewer" if by_reviewer else "ai",
                }
                for f, c, r in items
            ],
            validator=True,
        )
        reviews = {r.id: r for r in output.reviews}
    except LLMError as exc:
        llm_problem = f"AI validation was unavailable: {exc}"

    results = []
    for finding, clause, redline in items:
        checks = _automatic_checks(finding, clause, redline, by_reviewer)
        problems = [AUTOMATIC_FEEDBACK[name] for name, ok in checks.items() if ok is False]
        review = reviews.get(finding.key)
        checks |= {name: getattr(review, name) if review else None for name in LLM_CHECKS}

        if problems or (review and not all(getattr(review, name) for name in LLM_CHECKS)):
            status = "failed"
        elif review is None or not review.certain:
            status = "inconclusive"
        else:
            status = "passed"
        feedback = " ".join([*problems, review.feedback if review else llm_problem])
        results.append(
            Validation(
                finding_key=finding.key,
                attempt=attempts.get(finding.key, 0) + 1,
                validated_text=redline.proposed_text,
                status=status,
                checks=checks,
                feedback=feedback,
            )
        )
    return results
