import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

EMBEDDING_DIM = 384


class Base(DeclarativeBase):
    pass


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def cascade_fk(target: str, **kwargs):
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), index=True, **kwargs)


class Contract(Base):
    __tablename__ = "contracts"

    id: Mapped[uuid.UUID] = uuid_pk()
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    # Extracted text blocks: [{text, page, paragraph, is_heading}]
    blocks: Mapped[list] = mapped_column(JSONB)
    # uploaded | analysing | analysed | failed
    status: Mapped[str] = mapped_column(String(20), default="uploaded")
    current_step: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = created_at()
    analysed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    clauses: Mapped[list["ContractClause"]] = relationship(
        back_populates="contract", order_by="ContractClause.position", cascade="all, delete-orphan"
    )
    findings: Mapped[list["ComplianceFinding"]] = relationship(
        back_populates="contract", order_by="ComplianceFinding.position", cascade="all, delete-orphan"
    )


class ContractClause(Base):
    __tablename__ = "contract_clauses"
    __table_args__ = (UniqueConstraint("contract_id", "clause_ref"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    contract_id: Mapped[uuid.UUID] = cascade_fk("contracts.id")
    position: Mapped[int] = mapped_column(Integer)
    clause_ref: Mapped[str] = mapped_column(String(20))
    number: Mapped[str | None] = mapped_column(String(20))
    heading: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    paragraph_start: Mapped[int | None] = mapped_column(Integer)

    contract: Mapped[Contract] = relationship(back_populates="clauses")


class PlaybookRule(Base):
    __tablename__ = "playbook_rules"

    rule_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    rule_name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(50), index=True)
    description: Mapped[str] = mapped_column(Text)
    # Parameters read by services/rule_evaluator.py
    condition: Mapped[dict] = mapped_column(JSONB)
    # Terms that link a clause to this rule's category in the structured lookup
    keywords: Mapped[list] = mapped_column(JSONB)
    severity: Mapped[str] = mapped_column(String(10))
    active: Mapped[bool] = mapped_column(default=True)


class PlaybookEmbedding(Base):
    __tablename__ = "playbook_embeddings"

    rule_id: Mapped[str] = mapped_column(
        ForeignKey("playbook_rules.rule_id", ondelete="CASCADE"), primary_key=True
    )
    rule_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    # {model, category, rule_version}
    meta: Mapped[dict] = mapped_column("metadata", JSONB)

    rule: Mapped[PlaybookRule] = relationship()


class ComplianceFinding(Base):
    __tablename__ = "compliance_findings"

    id: Mapped[uuid.UUID] = uuid_pk()
    contract_id: Mapped[uuid.UUID] = cascade_fk("contracts.id")
    clause_id: Mapped[uuid.UUID] = cascade_fk("contract_clauses.id")
    # Null for observations that no playbook rule covers
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("playbook_rules.rule_id"))
    rule_version: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    # playbook | observation
    kind: Mapped[str] = mapped_column(String(20))
    # compliant | non_compliant | indeterminate | not_applicable
    status: Mapped[str] = mapped_column(String(20))
    explanation: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str | None] = mapped_column(Text)
    missing_information: Mapped[str | None] = mapped_column(Text)
    # deterministic | llm | deterministic+llm
    method: Mapped[str] = mapped_column(String(30))
    # {structured, semantic, similarity}
    retrieval: Mapped[dict | None] = mapped_column(JSONB)
    # not_required | pending_approval | needs_human_review | accepted | rejected | modified | escalated
    review_status: Mapped[str] = mapped_column(String(30), index=True)
    created_at: Mapped[datetime] = created_at()

    contract: Mapped[Contract] = relationship(back_populates="findings")
    clause: Mapped[ContractClause] = relationship()
    rule: Mapped[PlaybookRule | None] = relationship()
    risk: Mapped["RiskAssessment"] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
    redline: Mapped["RedlineSuggestion | None"] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
    decisions: Mapped[list["ReviewDecision"]] = relationship(
        back_populates="finding", order_by="ReviewDecision.created_at", cascade="all, delete-orphan"
    )


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[uuid.UUID] = uuid_pk()
    finding_id: Mapped[uuid.UUID] = cascade_fk("compliance_findings.id", unique=True)
    severity: Mapped[str] = mapped_column(String(10))
    confidence_level: Mapped[str] = mapped_column(String(10))
    # Weighted heuristic, not a calibrated probability
    confidence_score: Mapped[float] = mapped_column(Float)
    factors: Mapped[dict] = mapped_column(JSONB)
    # none | human_review | redline_mandatory_review | redline
    route: Mapped[str] = mapped_column(String(30))
    rationale: Mapped[str] = mapped_column(Text)

    finding: Mapped[ComplianceFinding] = relationship(back_populates="risk")


class RedlineSuggestion(Base):
    __tablename__ = "redline_suggestions"

    id: Mapped[uuid.UUID] = uuid_pk()
    finding_id: Mapped[uuid.UUID] = cascade_fk("compliance_findings.id", unique=True)
    # Exact passage of the clause that would be replaced
    original_text: Mapped[str] = mapped_column(Text)
    # The AI suggestion. Never overwritten by a reviewer's edit.
    proposed_text: Mapped[str] = mapped_column(Text)
    reviewer_text: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    assumptions: Mapped[list] = mapped_column(JSONB)
    legal_notes: Mapped[list] = mapped_column(JSONB)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = created_at()

    finding: Mapped[ComplianceFinding] = relationship(back_populates="redline")
    validations: Mapped[list["ValidationResult"]] = relationship(
        back_populates="redline", order_by="ValidationResult.attempt", cascade="all, delete-orphan"
    )


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id: Mapped[uuid.UUID] = uuid_pk()
    redline_id: Mapped[uuid.UUID] = cascade_fk("redline_suggestions.id")
    attempt: Mapped[int] = mapped_column(Integer)
    # ai | reviewer
    source: Mapped[str] = mapped_column(String(10))
    validated_text: Mapped[str] = mapped_column(Text)
    # passed | failed | inconclusive
    status: Mapped[str] = mapped_column(String(20))
    checks: Mapped[dict] = mapped_column(JSONB)
    feedback: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()

    redline: Mapped[RedlineSuggestion] = relationship(back_populates="validations")


class ReviewDecision(Base):
    """Append-only audit trail of human decisions."""

    __tablename__ = "review_decisions"

    id: Mapped[uuid.UUID] = uuid_pk()
    finding_id: Mapped[uuid.UUID] = cascade_fk("compliance_findings.id")
    redline_id: Mapped[uuid.UUID | None] = cascade_fk("redline_suggestions.id")
    # accept | reject | modify | escalate
    decision: Mapped[str] = mapped_column(String(10))
    reviewer: Mapped[str] = mapped_column(String(100))
    reason: Mapped[str | None] = mapped_column(Text)
    modified_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()

    finding: Mapped[ComplianceFinding] = relationship(back_populates="decisions")
