"""Records human decisions. Each decision adds to the audit trail; none is overwritten."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import validation
from app.database.models import ComplianceFinding, ReviewDecision, ValidationResult
from app.schemas.api import DecisionIn
from app.schemas.workflow import Clause, Finding, Redline, RetrievedRule, Validation

RESULTING_STATUS = {
    "accept": "accepted",
    "reject": "rejected",
    "modify": "modified",
    "escalate": "escalated",
}


class InvalidDecision(ValueError):
    pass


def _check(finding: ComplianceFinding, body: DecisionIn) -> None:
    redline = finding.redline
    if finding.review_status == "not_required":
        raise InvalidDecision("This finding does not need a review decision.")
    if body.decision == "modify" and not body.modified_text:
        raise InvalidDecision("Provide the replacement text for a modification.")
    if body.decision != "modify" and body.modified_text:
        raise InvalidDecision("Replacement text is only allowed with the 'modify' decision.")
    if not redline and body.decision in ("modify", "reject"):
        raise InvalidDecision("This finding has no redline. Accept the clause as written, or escalate it.")
    if body.decision == "accept" and not body.reason:
        if not redline:
            raise InvalidDecision("Give a reason for accepting the clause as written.")
        ai_results = [v for v in redline.validations if v.source == "ai"]
        if not ai_results or ai_results[-1].status != "passed":
            raise InvalidDecision("This redline did not pass validation. Give a reason for accepting it.")


def _revalidate(finding: ComplianceFinding, text: str) -> Validation:
    """Runs the validation agent on the reviewer's wording."""
    rule = finding.rule
    clause = Clause.model_validate(finding.clause, from_attributes=True)
    subject = Finding(
        key=str(finding.id),
        clause_ref=clause.clause_ref,
        rule=RetrievedRule(
            rule_id=rule.rule_id, version=rule.version, rule_name=rule.rule_name, category=rule.category,
            description=rule.description, condition=rule.condition, severity=rule.severity,
            **finding.retrieval,
        ),
        status=finding.status,
        explanation=finding.explanation,
        evidence=finding.evidence,
        method=finding.method,
        rule_match=1.0,
    )
    draft = Redline(
        finding_key=subject.key, original_text=finding.redline.original_text, proposed_text=text,
        explanation="", assumptions=[], legal_notes=[],
    )
    attempts = {subject.key: len(finding.redline.validations)}
    return validation.run([(subject, clause, draft)], attempts, by_reviewer=True)[0]


def record_decision(db: Session, finding: ComplianceFinding, body: DecisionIn) -> ComplianceFinding:
    _check(finding, body)
    result = _revalidate(finding, body.modified_text) if body.decision == "modify" else None

    # Lock the row, so that two reviewers cannot interleave their decisions.
    db.execute(select(ComplianceFinding.id).where(ComplianceFinding.id == finding.id).with_for_update())
    redline = finding.redline
    db.add(
        ReviewDecision(
            finding_id=finding.id,
            redline_id=redline.id if redline else None,
            decision=body.decision,
            reviewer=body.reviewer,
            reason=body.reason,
            modified_text=body.modified_text,
        )
    )
    if redline:
        redline.reviewer_text = body.modified_text
    if result:
        redline.validations.append(
            ValidationResult(source="reviewer", **result.model_dump(exclude={"finding_key"}))
        )
    finding.review_status = RESULTING_STATUS[body.decision]
    db.commit()
    db.refresh(finding)
    return finding
