"""Agent 3: rates severity and confidence, and chooses the route for each finding.

The score is a transparent weighted heuristic, not a calibrated probability.
"""
from app.schemas.workflow import ConfidenceLevel, Finding, Risk, Route, Severity, Validation

HIGH_THRESHOLD = 0.85
MEDIUM_THRESHOLD = 0.60

WEIGHTS = {
    "extraction_quality": 0.15,
    "retrieval_relevance": 0.15,
    "evidence_quality": 0.25,
    "rule_match": 0.25,
    "validation": 0.20,
}
VALIDATION_SCORES = {"passed": 1.0, "inconclusive": 0.5, "failed": 0.0}


def score(factors: dict[str, float]) -> float:
    """Weighted average of the factors known so far. Validation is added once it has run."""
    total = sum(WEIGHTS[name] for name in factors)
    return round(sum(WEIGHTS[name] * value for name, value in factors.items()) / total, 3)


def level(value: float) -> ConfidenceLevel:
    if value >= HIGH_THRESHOLD:
        return "high"
    return "medium" if value >= MEDIUM_THRESHOLD else "low"


def _retrieval_relevance(finding: Finding) -> float:
    rule = finding.rule
    if rule is None:
        return 0.0
    if rule.structured:
        return 1.0 if rule.semantic else 0.85
    return min(0.8, rule.similarity)


def _route(finding: Finding, confidence: ConfidenceLevel) -> tuple[Route, str]:
    if finding.kind == "observation":
        return "none", "Outside the playbook. Shown for information only."
    if finding.status in ("compliant", "not_applicable"):
        return "none", "No change is needed under this rule."
    if finding.status == "indeterminate":
        return "human_review", "The facts needed to decide are missing, so a person must review it."
    if not finding.evidence:
        return "human_review", "No verified clause evidence, so no redline is generated."
    if confidence == "low":
        return "human_review", "Confidence is low, so no redline is generated."
    if confidence == "medium":
        return "redline_mandatory_review", "Confidence is medium, so close legal review is required."
    if finding.rule and finding.rule.condition.get("mandatory_review"):
        return "redline_mandatory_review", "The playbook requires this deviation to be escalated."
    return "redline", "Confidence is high. A redline is drafted for human approval."


def _severity(finding: Finding) -> Severity:
    if finding.rule and finding.status in ("non_compliant", "indeterminate"):
        return finding.rule.severity
    return "low"


def run(findings: list[Finding], extraction_quality: float) -> list[Risk]:
    risks = []
    for finding in findings:
        factors = {
            "extraction_quality": extraction_quality,
            "retrieval_relevance": _retrieval_relevance(finding),
            "evidence_quality": 1.0 if finding.evidence or finding.status == "not_applicable" else 0.0,
            "rule_match": finding.rule_match,
        }
        value = score(factors)
        route, rationale = _route(finding, level(value))
        risks.append(
            Risk(
                finding_key=finding.key,
                severity=_severity(finding),
                confidence_level=level(value),
                confidence_score=value,
                factors=factors,
                route=route,
                rationale=rationale,
            )
        )
    return risks


def with_validation(risk: Risk, validation: Validation) -> Risk:
    """Updates the confidence with the validation result. The route is already decided."""
    factors = {**risk.factors, "validation": VALIDATION_SCORES[validation.status]}
    value = score(factors)
    return risk.model_copy(
        update={"factors": factors, "confidence_score": value, "confidence_level": level(value)}
    )
