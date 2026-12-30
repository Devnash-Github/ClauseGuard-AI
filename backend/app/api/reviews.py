import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.database.models import ComplianceFinding, PlaybookRule, RedlineSuggestion, ReviewDecision
from app.database.session import get_db
from app.schemas.api import DecisionIn, DecisionOut, FindingOut, HistoryItem, RuleOut, SystemOut
from app.services.reviews import InvalidDecision, record_decision

router = APIRouter(prefix="/api")
Db = Annotated[Session, Depends(get_db)]


def _decide(db: Session, finding: ComplianceFinding, body: DecisionIn) -> ComplianceFinding:
    try:
        return record_decision(db, finding, body)
    except InvalidDecision as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


@router.patch("/redlines/{redline_id}/decision", response_model=FindingOut, tags=["reviews"])
def decide_redline(redline_id: uuid.UUID, body: DecisionIn, db: Db):
    redline = db.get(RedlineSuggestion, redline_id)
    if redline is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Redline not found.")
    return _decide(db, redline.finding, body)


@router.patch("/findings/{finding_id}/decision", response_model=FindingOut, tags=["reviews"])
def decide_finding(finding_id: uuid.UUID, body: DecisionIn, db: Db):
    """For findings without a redline, such as an uncertain jurisdiction."""
    finding = db.get(ComplianceFinding, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found.")
    if finding.redline:
        raise HTTPException(status.HTTP_409_CONFLICT, "This finding has a redline. Decide on the redline.")
    return _decide(db, finding, body)


@router.get("/review-history", response_model=list[HistoryItem], tags=["reviews"])
def review_history(db: Db):
    decisions = db.scalars(
        select(ReviewDecision)
        .order_by(ReviewDecision.created_at.desc())
        .limit(200)
        .options(
            joinedload(ReviewDecision.finding).options(
                joinedload(ComplianceFinding.contract),
                joinedload(ComplianceFinding.clause),
                joinedload(ComplianceFinding.rule),
            )
        )
    ).all()
    return [
        HistoryItem(
            **DecisionOut.model_validate(d).model_dump(),
            contract_id=d.finding.contract_id,
            contract_filename=d.finding.contract.filename,
            clause_ref=d.finding.clause.clause_ref,
            clause_heading=d.finding.clause.heading,
            rule_id=d.finding.rule_id,
            rule_name=d.finding.rule.rule_name if d.finding.rule else None,
        )
        for d in decisions
    ]


@router.get("/playbook", response_model=list[RuleOut], tags=["playbook"])
def read_playbook(db: Db):
    return db.scalars(select(PlaybookRule).order_by(PlaybookRule.rule_id)).all()


@router.get("/system", response_model=SystemOut, tags=["info"])
def read_system():
    """Non-secret configuration for the Settings page."""
    settings = get_settings()
    return SystemOut(
        llm_configured=settings.llm_configured,
        llm_model=settings.groq_model,
        validation_model=settings.groq_validation_model,
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model,
        max_upload_mb=settings.max_upload_mb,
    )
