import hashlib
import re
import uuid
from pathlib import PurePosixPath
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer, joinedload, selectinload

from app.core.config import get_settings
from app.database.models import ComplianceFinding, Contract, RedlineSuggestion, RiskAssessment
from app.database.session import get_db
from app.schemas.api import (
    ContractDetail,
    ContractListItem,
    ContractOut,
    ContractSummary,
    DashboardOut,
    FindingOut,
    RedlineOut,
    RedlineWithContext,
)
from app.services.analysis import AnalysisConflict, claim_contract, run_analysis
from app.services.document_processor import MIME_TYPES, DocumentError, extract_document
from app.services.export import build_review_document
from app.services.llm import LLMNotConfiguredError

router = APIRouter(prefix="/api", tags=["contracts"])
Db = Annotated[Session, Depends(get_db)]

PENDING = ("pending_approval", "needs_human_review")
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def get_contract(contract_id: uuid.UUID, db: Db) -> Contract:
    contract = db.get(Contract, contract_id)
    if contract is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contract not found.")
    return contract


ContractDep = Annotated[Contract, Depends(get_contract)]


def get_analysed_contract(contract: ContractDep) -> Contract:
    if contract.status != "analysed":
        raise HTTPException(status.HTTP_409_CONFLICT, "This contract has not been analysed yet.")
    return contract


AnalysedDep = Annotated[Contract, Depends(get_analysed_contract)]


@router.post("/contracts/upload", response_model=ContractOut, status_code=status.HTTP_201_CREATED)
def upload_contract(file: UploadFile, db: Db):
    # Some browsers send a full path, so keep the last part only.
    filename = PurePosixPath((file.filename or "").replace("\\", "/")).name[-255:]
    file_type = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if file_type not in MIME_TYPES or file.content_type not in MIME_TYPES[file_type]:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PDF or DOCX file.")

    limit_mb = get_settings().max_upload_mb
    data = file.file.read(limit_mb * 1024 * 1024 + 1)
    if len(data) > limit_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"The file is larger than {limit_mb} MB.")
    try:
        document = extract_document(data, file_type)
    except DocumentError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    contract = Contract(
        filename=filename,
        file_type=file_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=document.page_count,
        blocks=[b.model_dump() for b in document.blocks],
        status="uploaded",
        warnings=[],
    )
    db.add(contract)
    db.commit()
    return contract


@router.post(
    "/contracts/{contract_id}/analyse", response_model=ContractOut, status_code=status.HTTP_202_ACCEPTED
)
def analyse_contract(contract: ContractDep, db: Db, tasks: BackgroundTasks):
    """Starts the analysis. Poll GET /api/contracts/{contract_id} until `status` changes."""
    if not get_settings().llm_configured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(LLMNotConfiguredError()))
    try:
        claim_contract(db, contract)
    except AnalysisConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    tasks.add_task(run_analysis, contract.id)
    db.refresh(contract)
    return contract


def _list_items(db: Session, limit: int | None = None) -> list[ContractListItem]:
    contracts = db.scalars(
        select(Contract).options(defer(Contract.blocks)).order_by(Contract.created_at.desc()).limit(limit)
    ).all()
    counts = {
        row.contract_id: row
        for row in db.execute(
            select(
                ComplianceFinding.contract_id,
                func.count().filter(ComplianceFinding.status == "non_compliant").label("violations"),
                func.count().filter(ComplianceFinding.review_status.in_(PENDING)).label("pending"),
            ).group_by(ComplianceFinding.contract_id)
        )
    }
    items = []
    for contract in contracts:
        row = counts.get(contract.id)
        items.append(
            ContractListItem(
                **ContractOut.model_validate(contract).model_dump(),
                violations=row.violations if row else 0,
                pending_reviews=row.pending if row else 0,
            )
        )
    return items


@router.get("/contracts", response_model=list[ContractListItem])
def list_contracts(db: Db):
    return _list_items(db)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Db):
    findings = select(func.count()).select_from(ComplianceFinding)
    return DashboardOut(
        total_contracts=db.scalar(select(func.count()).select_from(Contract)),
        analysed_contracts=db.scalar(
            select(func.count()).select_from(Contract).where(Contract.status == "analysed")
        ),
        pending_reviews=db.scalar(findings.where(ComplianceFinding.review_status.in_(PENDING))),
        high_risk_findings=db.scalar(
            findings.join(RiskAssessment).where(
                ComplianceFinding.status == "non_compliant",
                RiskAssessment.severity.in_(("critical", "high")),
            )
        ),
        recent_contracts=_list_items(db, limit=5),
    )


@router.get("/contracts/{contract_id}", response_model=ContractDetail)
def read_contract(contract: ContractDep):
    findings = [f for f in contract.findings if f.kind == "playbook"]
    pending = sum(f.review_status in PENDING for f in findings)
    summary = ContractSummary(
        clauses=len(contract.clauses),
        violations=sum(f.status == "non_compliant" for f in findings),
        review_required=sum(f.status == "indeterminate" for f in findings),
        compliant=sum(f.status == "compliant" for f in findings),
        observations=len(contract.findings) - len(findings),
        pending_reviews=pending,
        decided=sum(f.review_status != "not_required" for f in findings) - pending,
    )
    return ContractDetail(
        **ContractOut.model_validate(contract).model_dump(),
        warnings=contract.warnings,
        clauses=contract.clauses,
        summary=summary,
    )


@router.get("/contracts/{contract_id}/findings", response_model=list[FindingOut])
def read_findings(contract: AnalysedDep, db: Db):
    return db.scalars(
        select(ComplianceFinding)
        .where(ComplianceFinding.contract_id == contract.id)
        .order_by(ComplianceFinding.position)
        .options(
            joinedload(ComplianceFinding.clause),
            joinedload(ComplianceFinding.rule),
            joinedload(ComplianceFinding.risk),
            joinedload(ComplianceFinding.redline).selectinload(RedlineSuggestion.validations),
            selectinload(ComplianceFinding.decisions),
        )
    ).all()


@router.get("/contracts/{contract_id}/redlines", response_model=list[RedlineWithContext])
def read_redlines(contract: AnalysedDep):
    return [
        RedlineWithContext(
            **RedlineOut.model_validate(f.redline).model_dump(),
            clause_ref=f.clause.clause_ref,
            clause_heading=f.clause.heading,
            rule_id=f.rule_id,
            review_status=f.review_status,
        )
        for f in contract.findings
        if f.redline
    ]


@router.get("/contracts/{contract_id}/export", response_class=Response)
def export_contract(contract: AnalysedDep):
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", contract.filename.rsplit(".", 1)[0]).strip("_") or "contract"
    return Response(
        build_review_document(contract),
        media_type=DOCX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{stem}_review.docx"'},
    )
