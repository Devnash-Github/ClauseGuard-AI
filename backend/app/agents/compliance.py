"""Agent 2: compares clauses with the retrieved playbook rules.

A deterministic check runs for every rule, and the LLM assesses the same pair independently.
For numeric rules the deterministic result wins. For the others, disagreement goes to a human.
"""
from typing import Literal

from pydantic import BaseModel

from app.schemas.workflow import Clause, ComplianceStatus, Finding, RetrievedRule
from app.services.llm import invoke_structured
from app.services.rule_evaluator import NUMERIC_CHECKS, Evaluation, damages_exclusion, evaluate
from app.services.text_utils import find_quote, passage

BATCH_SIZE = 4  # clauses per LLM call, to stay inside token-per-minute limits

PROMPT = """You are a contract compliance analyst for Zycus, the customer.
For each clause, assess every rule listed with it. Return one assessment per clause and rule pair.

Status:
- compliant: the clause addresses the rule's subject and satisfies it.
- non_compliant: the clause clearly breaks the rule.
- indeterminate: the clause addresses the subject but a fact needed to decide is missing.
- not_applicable: the clause does not address the rule's subject.

Rules for your answer:
- evidence_quotes: copy exact, complete sentences from the clause that support the status. Include every
  sentence that breaks the rule. Leave empty for not_applicable.
- explanation: one or two plain sentences.
- missing_information: what a reviewer needs to find out, or null.
- Judge only what is written. Never assume facts, and never report a violation without evidence.

Also return observations: terms that are materially unfavourable to the customer and that none of that
clause's rules cover, such as broad exclusions of damages, waived remedies or one-sided rights. Give at most
one per clause, only when a lawyer would want to know. Do not repeat a rule assessment, and do not report
neutral boilerplate. An empty list is fine."""


class Assessment(BaseModel):
    clause_id: str
    rule_id: str
    status: Literal["compliant", "non_compliant", "indeterminate", "not_applicable"]
    explanation: str
    evidence_quotes: list[str]
    missing_information: str | None


class Observation(BaseModel):
    clause_id: str
    explanation: str
    evidence_quote: str


class ComplianceOutput(BaseModel):
    assessments: list[Assessment]
    observations: list[Observation]


def merge(
    clause: Clause, rule: RetrievedRule, checked: Evaluation | None, judged: Assessment | None
) -> Finding:
    """Combines the deterministic and LLM results into one finding."""
    quotes = [find_quote(clause.text, q) for q in judged.evidence_quotes] if judged else []
    llm_spans = [q for q in quotes if q]

    def finding(status: ComplianceStatus, explanation: str, spans, method, match, missing=None):
        return Finding(
            key=f"{clause.clause_ref}-{rule.rule_id}",
            clause_ref=clause.clause_ref,
            rule=rule,
            status=status,
            explanation=explanation,
            evidence=passage(clause.text, spans),
            missing_information=missing,
            method=method,
            rule_match=match,
        )

    if checked:
        numeric = rule.condition["type"] in NUMERIC_CHECKS
        agrees = judged is not None and judged.status == checked.status
        if checked.status == "indeterminate":
            method = "deterministic+llm" if agrees else "deterministic"
            return finding("indeterminate", checked.explanation, checked.spans, method, 0.3,
                           checked.missing_information)
        if agrees:
            spans = checked.spans if numeric else checked.spans + llm_spans
            return finding(checked.status, f"{checked.explanation} {judged.explanation}", spans,
                           "deterministic+llm", 1.0)
        # A passing number does not settle the "without penalty" half of the renewal rule.
        open_condition = rule.condition.get("no_penalty") and checked.status == "compliant"
        opposed = judged is not None and judged.status in ("compliant", "non_compliant")
        if opposed and llm_spans and (not numeric or open_condition):
            return finding(
                "indeterminate",
                f"The automated check and the AI assessment disagree. Check: {checked.explanation} "
                f"AI: {judged.explanation}",
                checked.spans + llm_spans, "deterministic+llm", 0.3,
                "A reviewer must decide which reading is correct.")
        return finding(checked.status, checked.explanation, checked.spans, "deterministic", 0.8)

    if judged is None:
        if not rule.structured:
            return finding("not_applicable", "The clause does not address this rule.", [], "deterministic", 0.8)
        return finding("indeterminate", "The clause could not be assessed against this rule.", [],
                       "llm", 0.0, "The AI returned no assessment. Review the clause manually.")

    if judged.status == "not_applicable":
        return finding("not_applicable", judged.explanation, [], "llm", 0.8)
    if not llm_spans:
        if not rule.structured:
            return finding("not_applicable", "No supporting text for this rule was found in the clause.",
                           [], "llm", 0.5)
        return finding("indeterminate", judged.explanation, [], "llm", 0.2,
                       "The supporting text could not be verified in the clause.")
    return finding(judged.status, judged.explanation, llm_spans, "llm", 0.5, judged.missing_information)


def run(clauses: list[Clause], retrieved: dict[str, list[RetrievedRule]]) -> list[Finding]:
    findings: list[Finding] = []
    for start in range(0, len(clauses), BATCH_SIZE):
        batch = clauses[start : start + BATCH_SIZE]
        output = invoke_structured(
            ComplianceOutput,
            PROMPT,
            [
                {
                    "clause_id": c.clause_ref,
                    "heading": c.heading,
                    "text": c.text,
                    "rules": [
                        {"rule_id": r.rule_id, "description": r.description}
                        for r in retrieved.get(c.clause_ref, [])
                    ],
                }
                for c in batch
            ],
        )
        judged = {(a.clause_id, a.rule_id): a for a in output.assessments}
        for clause in batch:
            clause_findings = [
                merge(clause, rule, evaluate(rule.condition, clause.text),
                      judged.get((clause.clause_ref, rule.rule_id)))
                for rule in retrieved.get(clause.clause_ref, [])
            ]
            findings += clause_findings
            findings += _observations(clause, clause_findings, output.observations)
    return findings


def _observations(
    clause: Clause, clause_findings: list[Finding], observations: list[Observation]
) -> list[Finding]:
    if spans := damages_exclusion(clause.text):
        return [
            _observation(
                clause,
                "The clause excludes indirect or consequential damages. This is not a playbook violation, but "
                "legal may want to consider whether it is acceptable.",
                passage(clause.text, spans),
                "deterministic",
            )
        ]
    covered = " ".join(f.evidence for f in clause_findings if f.evidence)
    for item in observations:
        span = find_quote(clause.text, item.evidence_quote) if item.clause_id == clause.clause_ref else None
        evidence = passage(clause.text, [span]) if span else None
        if evidence and evidence not in covered:
            return [_observation(clause, item.explanation, evidence, "llm")]
    return []


def _observation(clause: Clause, explanation: str, evidence: str, method: str) -> Finding:
    return Finding(
        key=f"{clause.clause_ref}-OBS",
        clause_ref=clause.clause_ref,
        rule=None,
        kind="observation",
        status="not_applicable",
        explanation=explanation,
        evidence=evidence,
        missing_information="No playbook rule covers this term.",
        method=method,
        rule_match=0.0,
    )
