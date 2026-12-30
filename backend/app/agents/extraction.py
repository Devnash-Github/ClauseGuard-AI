"""Agent 1: turns extracted text into clauses. Makes no compliance decisions."""
import re

from pydantic import BaseModel

from app.schemas.workflow import Clause, ExtractionResult, TextBlock
from app.services.llm import LLMError, invoke_structured
from app.services.segmentation import build_clauses, segment

MAX_LLM_BLOCKS = 200

_INJECTION = re.compile(
    r"(ignore|disregard|override)\s+(all\s+|any\s+)?(previous|prior|above|earlier)\s+(instructions|prompts)"
    r"|you are now|system prompt|as an ai\b",
    re.IGNORECASE,
)

PROMPT = """You find where each top-level clause begins in a contract.
You receive numbered text blocks. Return the block_index where each clause starts and a short heading,
taken from the text where one exists. Skip the title, parties, recitals and signature blocks.
Do not judge the clauses."""


class ClauseStart(BaseModel):
    block_index: int
    heading: str


class ClauseStarts(BaseModel):
    clauses: list[ClauseStart]


def _segment_with_llm(blocks: list[TextBlock]) -> list[Clause]:
    """The LLM only picks boundaries. Clause text always comes from the document."""
    payload = [{"block_index": i, "text": b.text[:200]} for i, b in enumerate(blocks[:MAX_LLM_BLOCKS])]
    result = invoke_structured(ClauseStarts, PROMPT, payload)
    starts = {c.block_index: c.heading for c in result.clauses if 0 <= c.block_index < len(blocks)}
    clauses = build_clauses(blocks, [(i, starts[i], "") for i in sorted(starts)], numbered=False)
    # Here the first block is body text as well as a boundary, so keep it.
    for clause, index in zip(clauses, sorted(starts), strict=True):
        first = blocks[index].text
        if clause.text != first and first.strip().lower() != clause.heading.strip().lower():
            clause.text = f"{first}\n{clause.text}"
    return clauses


def run(blocks: list[TextBlock]) -> ExtractionResult:
    warnings = []
    quality = 1.0
    clauses = segment(blocks)

    if not clauses:
        quality = 0.6
        try:
            clauses = _segment_with_llm(blocks)
            warnings.append("No clear clause headings were found, so AI suggested the clause boundaries.")
        except LLMError as exc:
            warnings.append(f"AI-assisted segmentation failed: {exc}")
    if not clauses:
        quality = 0.3
        clauses = [
            Clause(
                clause_ref="C1",
                number=None,
                heading="Entire document",
                text="\n".join(b.text for b in blocks),
                page_start=blocks[0].page,
                page_end=blocks[-1].page,
                paragraph_start=blocks[0].paragraph,
            )
        ]
        warnings.append("Clauses could not be separated, so the document was reviewed as one clause.")

    if any(_INJECTION.search(b.text) for b in blocks):
        warnings.append(
            "The document contains wording that looks like instructions to an AI system. "
            "It was treated as contract text only."
        )
    return ExtractionResult(clauses=clauses, warnings=warnings, quality=quality)
