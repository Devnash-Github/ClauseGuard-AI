"""LangGraph workflow connecting the five agents.

extraction -> compliance -> risk -> (router) -> redline -> validation -> human_review
                                       |           ^            |
                                       |           +-- retry ---+  (once)
                                       +--> human_review

One run handles one contract. Each finding carries its own route, so a contract can contain
both findings that get a redline and findings that go straight to a person.
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import sessionmaker

from app.agents import compliance, extraction, redline, risk, validation
from app.retrieval.hybrid import retrieve_rules
from app.schemas.workflow import (
    Clause,
    Finding,
    Redline,
    RetrievedRule,
    Risk,
    TextBlock,
    Validation,
)
from app.services.llm import LLMError

MAX_RETRIES = 1
REDLINE_ROUTES = ("redline", "redline_mandatory_review")


class WorkflowState(TypedDict, total=False):
    contract_id: str
    contract_metadata: dict
    extracted_text: list[TextBlock]
    clauses: list[Clause]
    extraction_quality: float
    retrieved_rules: dict[str, list[RetrievedRule]]
    compliance_findings: list[Finding]
    risk_assessments: dict[str, Risk]
    redline_suggestions: dict[str, Redline]
    # Every attempt, oldest first
    validation_results: dict[str, list[Validation]]
    review_status: dict[str, str]
    retry_count: int
    warnings: list[str]
    errors: list[str]


def _failed(state: WorkflowState) -> list[str]:
    return [
        key
        for key, results in state.get("validation_results", {}).items()
        if results[-1].status == "failed"
    ]


def _drafting_queue(state: WorkflowState) -> list[Finding]:
    routes = state["risk_assessments"]
    return [f for f in state["compliance_findings"] if routes[f.key].route in REDLINE_ROUTES]


def route_by_confidence(state: WorkflowState) -> str:
    return "redline" if _drafting_queue(state) else "human_review"


def route_after_validation(state: WorkflowState) -> str:
    return "retry" if _failed(state) and state["retry_count"] < MAX_RETRIES else "human_review"


def build_workflow(session_factory: sessionmaker):
    def extraction_node(state: WorkflowState) -> dict:
        result = extraction.run(state["extracted_text"])
        return {
            "clauses": result.clauses,
            "extraction_quality": result.quality,
            "warnings": result.warnings,
        }

    def compliance_node(state: WorkflowState) -> dict:
        clauses = state["clauses"]
        with session_factory() as db:
            retrieved = retrieve_rules(db, clauses)
        return {
            "retrieved_rules": retrieved,
            "compliance_findings": compliance.run(clauses, retrieved),
        }

    def risk_node(state: WorkflowState) -> dict:
        risks = risk.run(state["compliance_findings"], state["extraction_quality"])
        return {"risk_assessments": {r.finding_key: r for r in risks}}

    def redline_node(state: WorkflowState) -> dict:
        clauses = {c.clause_ref: c for c in state["clauses"]}
        failed = _failed(state)
        redlines = dict(state.get("redline_suggestions", {}))
        queue = _drafting_queue(state)
        previous = {}
        if failed:
            queue = [f for f in queue if f.key in failed]
            previous = {k: (redlines[k], state["validation_results"][k][-1]) for k in failed}
        update: dict = {"retry_count": state["retry_count"] + 1 if failed else 0}
        try:
            redlines |= {r.finding_key: r for r in redline.run(queue, clauses, previous)}
        except LLMError as exc:
            # The findings are still valid. They go to a person without a (new) redline.
            update["errors"] = [*state["errors"], f"Redline generation failed: {exc}"]
        return update | {"redline_suggestions": redlines}

    def validation_node(state: WorkflowState) -> dict:
        clauses = {c.clause_ref: c for c in state["clauses"]}
        findings = {f.key: f for f in state["compliance_findings"]}
        history = {k: list(v) for k, v in state.get("validation_results", {}).items()}
        pending = [
            (findings[key], clauses[findings[key].clause_ref], r)
            for key, r in state["redline_suggestions"].items()
            if len(history.get(key, [])) <= r.retry_count
        ]
        risks = dict(state["risk_assessments"])
        for result in validation.run(pending, {k: len(v) for k, v in history.items()}):
            history.setdefault(result.finding_key, []).append(result)
            risks[result.finding_key] = risk.with_validation(risks[result.finding_key], result)
        return {"validation_results": history, "risk_assessments": risks}

    def human_review_node(state: WorkflowState) -> dict:
        """Nothing is approved here. Every finding that matters waits for a person."""
        status = {}
        for finding in state["compliance_findings"]:
            results = state.get("validation_results", {}).get(finding.key)
            if state["risk_assessments"][finding.key].route == "none":
                status[finding.key] = "not_required"
            elif results and results[-1].status == "passed":
                status[finding.key] = "pending_approval"
            else:
                status[finding.key] = "needs_human_review"
        return {"review_status": status}

    graph = StateGraph(WorkflowState)
    graph.add_node("extraction", extraction_node)
    graph.add_node("compliance", compliance_node)
    graph.add_node("risk", risk_node)
    graph.add_node("redline", redline_node)
    graph.add_node("validation", validation_node)
    graph.add_node("human_review", human_review_node)

    graph.add_edge(START, "extraction")
    graph.add_edge("extraction", "compliance")
    graph.add_edge("compliance", "risk")
    graph.add_conditional_edges("risk", route_by_confidence, ["redline", "human_review"])
    graph.add_edge("redline", "validation")
    graph.add_conditional_edges(
        "validation", route_after_validation, {"retry": "redline", "human_review": "human_review"}
    )
    graph.add_edge("human_review", END)
    return graph.compile()
