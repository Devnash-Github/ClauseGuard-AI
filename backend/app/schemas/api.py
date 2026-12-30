"""Request and response models for /api."""
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.workflow import ComplianceStatus, ConfidenceLevel, Route, Severity, ValidationStatus

ReviewStatus = Literal[
    "not_required", "pending_approval", "needs_human_review", "accepted", "rejected", "modified", "escalated"
]
Decision = Literal["accept", "reject", "modify", "escalate"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]


class FromDb(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ContractOut(FromDb):
    id: uuid.UUID
    filename: str
    file_type: str
    size_bytes: int
    page_count: int | None
    status: Literal["uploaded", "analysing", "analysed", "failed"]
    current_step: str | None
    error: str | None
    created_at: datetime
    analysed_at: datetime | None


class ContractListItem(ContractOut):
    violations: int
    pending_reviews: int


class ClauseOut(FromDb):
    id: uuid.UUID
    clause_ref: str
    number: str | None
    heading: str
    text: str
    page_start: int | None
    page_end: int | None
    paragraph_start: int | None


class ContractSummary(BaseModel):
    clauses: int
    violations: int
    review_required: int
    compliant: int
    observations: int
    pending_reviews: int
    decided: int


class ContractDetail(ContractOut):
    warnings: list[str]
    clauses: list[ClauseOut]
    summary: ContractSummary


class RuleOut(FromDb):
    rule_id: str
    version: int
    rule_name: str
    category: str
    description: str
    condition: dict
    severity: Severity
    active: bool


class RiskOut(FromDb):
    severity: Severity
    confidence_level: ConfidenceLevel
    confidence_score: float
    factors: dict[str, float]
    route: Route
    rationale: str


class ValidationOut(FromDb):
    attempt: int
    source: Literal["ai", "reviewer"]
    validated_text: str
    status: ValidationStatus
    checks: dict[str, bool | None]
    feedback: str
    created_at: datetime


class RedlineOut(FromDb):
    id: uuid.UUID
    finding_id: uuid.UUID
    original_text: str
    proposed_text: str
    reviewer_text: str | None
    explanation: str
    assumptions: list[str]
    legal_notes: list[str]
    retry_count: int
    validations: list[ValidationOut]


class DecisionOut(FromDb):
    id: uuid.UUID
    decision: Decision
    reviewer: str
    reason: str | None
    modified_text: str | None
    created_at: datetime


class FindingOut(FromDb):
    id: uuid.UUID
    kind: Literal["playbook", "observation"]
    status: ComplianceStatus
    explanation: str
    evidence: str | None
    missing_information: str | None
    method: str
    retrieval: dict | None
    review_status: ReviewStatus
    clause: ClauseOut
    rule: RuleOut | None
    risk: RiskOut
    redline: RedlineOut | None
    decisions: list[DecisionOut]


class RedlineWithContext(RedlineOut):
    clause_ref: str
    clause_heading: str
    rule_id: str
    review_status: ReviewStatus


class DecisionIn(BaseModel):
    decision: Decision
    reviewer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] = "Reviewer"
    reason: Text | None = None
    modified_text: Text | None = None


class HistoryItem(DecisionOut):
    contract_id: uuid.UUID
    contract_filename: str
    clause_ref: str
    clause_heading: str
    rule_id: str | None
    rule_name: str | None


class DashboardOut(BaseModel):
    total_contracts: int
    analysed_contracts: int
    pending_reviews: int
    high_risk_findings: int
    recent_contracts: list[ContractListItem]


class SystemOut(BaseModel):
    llm_configured: bool
    llm_model: str
    validation_model: str
    embedding_provider: str
    embedding_model: str
    max_upload_mb: int
