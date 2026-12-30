"""Runs the workflow for a contract and saves the results."""
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database.models import (
    ComplianceFinding,
    Contract,
    ContractClause,
    PlaybookRule,
    RedlineSuggestion,
    ReviewDecision,
    RiskAssessment,
    ValidationResult,
)
from app.database.session import SessionLocal
from app.graph.workflow import WorkflowState, build_workflow
from app.retrieval.embeddings import EmbeddingConfigError
from app.schemas.workflow import TextBlock
from app.services.llm import LLMError

logger = logging.getLogger(__name__)


class AnalysisConflict(Exception):
    pass


def claim_contract(db: Session, contract: Contract) -> None:
    """Marks the contract as analysing, so that only one run can start."""
    reviewed = db.scalar(
        select(ReviewDecision.id)
        .join(ComplianceFinding)
        .where(ComplianceFinding.contract_id == contract.id)
        .limit(1)
    )
    if reviewed:
        raise AnalysisConflict(
            "This contract already has review decisions. Upload it again to run a new analysis."
        )
    claimed = db.execute(
        update(Contract)
        .where(Contract.id == contract.id, Contract.status != "analysing")
        .values(status="analysing", current_step="extraction", error=None)
    )
    db.commit()
    if claimed.rowcount == 0:
        raise AnalysisConflict("This contract is already being analysed.")


def fail_interrupted_runs(db: Session) -> None:
    """Runs live in this process, so any still marked 'analysing' at startup were cut off."""
    db.execute(
        update(Contract)
        .where(Contract.status == "analysing")
        .values(status="failed", current_step=None, error="The analysis was interrupted. Run it again.")
    )
    db.commit()


def run_analysis(contract_id: uuid.UUID) -> None:
    """Background task. Always leaves the contract as 'analysed' or 'failed'."""
    try:
        with SessionLocal() as db:
            contract = db.get(Contract, contract_id)
            state: WorkflowState = {
                "contract_id": str(contract_id),
                "contract_metadata": {"filename": contract.filename, "file_type": contract.file_type},
                "extracted_text": [TextBlock(**b) for b in contract.blocks],
                "retry_count": 0,
                "warnings": [],
                "errors": [],
            }
        for state in build_workflow(SessionLocal).stream(state, stream_mode="values"):
            _set_step(contract_id, state)
        with SessionLocal.begin() as db:
            _save(db, contract_id, state)
    except (LLMError, EmbeddingConfigError) as exc:
        _fail(contract_id, str(exc))
    except Exception as exc:
        # Log the type only: messages can include contract text.
        logger.error("Analysis of %s failed: %s", contract_id, type(exc).__name__)
        _fail(contract_id, "The analysis failed because of an internal error.")


def _set_step(contract_id: uuid.UUID, state: WorkflowState) -> None:
    """Works out the running step from the state, for progress display."""
    redlines = state.get("redline_suggestions")
    if redlines is not None:
        step = "validation"
    elif "risk_assessments" in state:
        step = "redline"
    elif "compliance_findings" in state:
        step = "risk"
    elif "clauses" in state:
        step = "compliance"
    else:
        step = "extraction"
    with SessionLocal.begin() as db:
        db.execute(update(Contract).where(Contract.id == contract_id).values(current_step=step))


def _fail(contract_id: uuid.UUID, message: str) -> None:
    with SessionLocal.begin() as db:
        db.execute(
            update(Contract)
            .where(Contract.id == contract_id)
            .values(status="failed", current_step=None, error=message)
        )


def _uncovered_rules(db: Session, state: WorkflowState) -> list[str]:
    covered = {
        f.rule.rule_id
        for f in state["compliance_findings"]
        if f.rule and f.status != "not_applicable"
    }
    rules = db.scalars(select(PlaybookRule).where(PlaybookRule.active).order_by(PlaybookRule.rule_id))
    return [
        f"No clause was found that addresses {r.rule_id} ({r.rule_name}). Check whether it is missing."
        for r in rules
        if r.rule_id not in covered
    ]


def _save(db: Session, contract_id: uuid.UUID, state: WorkflowState) -> None:
    contract = db.get(Contract, contract_id)
    # Replace the results of an earlier run. claim_contract() ensures none were reviewed.
    contract.findings.clear()
    db.flush()
    contract.clauses.clear()
    db.flush()

    clauses = {}
    for position, c in enumerate(state["clauses"]):
        clauses[c.clause_ref] = ContractClause(position=position, **c.model_dump())
    contract.clauses = list(clauses.values())
    db.flush()

    for position, f in enumerate(state["compliance_findings"]):
        r = state["risk_assessments"][f.key]
        finding = ComplianceFinding(
            clause_id=clauses[f.clause_ref].id,
            rule_id=f.rule.rule_id if f.rule else None,
            rule_version=f.rule.version if f.rule else None,
            position=position,
            retrieval=f.rule.model_dump(include={"structured", "semantic", "similarity"}) if f.rule else None,
            review_status=state["review_status"][f.key],
            risk=RiskAssessment(**r.model_dump(exclude={"finding_key"})),
            **f.model_dump(
                include={"kind", "status", "explanation", "evidence", "missing_information", "method"}
            ),
        )
        if redline := state.get("redline_suggestions", {}).get(f.key):
            finding.redline = RedlineSuggestion(
                **redline.model_dump(exclude={"finding_key"}),
                validations=[
                    ValidationResult(source="ai", **v.model_dump(exclude={"finding_key"}))
                    for v in state.get("validation_results", {}).get(f.key, [])
                ],
            )
        contract.findings.append(finding)

    contract.warnings = [*state["warnings"], *state["errors"], *_uncovered_rules(db, state)]
    contract.status = "analysed"
    contract.current_step = None
    contract.error = None
    contract.analysed_at = datetime.now(UTC)
