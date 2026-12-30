"""Typed data passed between the agents."""
from typing import Literal

from pydantic import BaseModel, Field

ComplianceStatus = Literal["compliant", "non_compliant", "indeterminate", "not_applicable"]
Severity = Literal["critical", "high", "medium", "low"]
ConfidenceLevel = Literal["high", "medium", "low"]
ValidationStatus = Literal["passed", "failed", "inconclusive"]
Route = Literal["none", "human_review", "redline_mandatory_review", "redline"]


class TextBlock(BaseModel):
    text: str
    page: int | None = None
    paragraph: int | None = None
    is_heading: bool = False


class Clause(BaseModel):
    clause_ref: str
    number: str | None
    heading: str
    text: str
    page_start: int | None = None
    page_end: int | None = None
    paragraph_start: int | None = None


class ExtractionResult(BaseModel):
    clauses: list[Clause]
    warnings: list[str] = []
    # 1.0 for numbered headings; lower for fallback segmentation
    quality: float


class RetrievedRule(BaseModel):
    rule_id: str
    version: int
    rule_name: str
    category: str
    description: str
    condition: dict
    severity: Severity
    structured: bool
    semantic: bool
    similarity: float


class Finding(BaseModel):
    key: str
    clause_ref: str
    rule: RetrievedRule | None
    kind: Literal["playbook", "observation"] = "playbook"
    status: ComplianceStatus
    explanation: str
    # Exact passage of the clause, or None when no evidence could be verified
    evidence: str | None
    missing_information: str | None = None
    method: Literal["deterministic", "llm", "deterministic+llm"]
    rule_match: float = Field(ge=0, le=1)


class Risk(BaseModel):
    finding_key: str
    severity: Severity
    confidence_level: ConfidenceLevel
    confidence_score: float
    factors: dict[str, float]
    route: Route
    rationale: str


class Redline(BaseModel):
    finding_key: str
    original_text: str
    proposed_text: str
    explanation: str
    assumptions: list[str]
    legal_notes: list[str]
    retry_count: int = 0


class Validation(BaseModel):
    finding_key: str
    attempt: int
    validated_text: str
    status: ValidationStatus
    checks: dict[str, bool | None]
    feedback: str
