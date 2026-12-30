"""Hybrid retrieval: structured rule lookup plus pgvector similarity, merged by rule ID."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import PlaybookEmbedding, PlaybookRule
from app.retrieval.embeddings import embed_texts
from app.schemas.workflow import Clause, RetrievedRule

SEMANTIC_TOP_K = 3
MIN_SIMILARITY = 0.35


def _mentions(text: str, keyword: str) -> bool:
    return re.search(rf"\b{re.escape(keyword)}\b", text, re.IGNORECASE) is not None


def _structured_match(clause: Clause, rule: PlaybookRule) -> bool:
    """A rule applies when its terms appear in the heading, or twice in the body."""
    if any(_mentions(clause.heading, k) for k in rule.keywords):
        return True
    pattern = "|".join(re.escape(k) for k in rule.keywords)
    return len(re.findall(rf"\b(?:{pattern})\b", clause.text, re.IGNORECASE)) >= 2


def retrieve_rules(db: Session, clauses: list[Clause]) -> dict[str, list[RetrievedRule]]:
    """Returns the relevant rules for each clause, keyed by clause reference."""
    if not clauses:
        return {}
    rules = db.scalars(
        select(PlaybookRule).where(PlaybookRule.active).order_by(PlaybookRule.rule_id)
    ).all()
    vectors = embed_texts([f"{c.heading}. {c.text}" for c in clauses])

    results = {}
    for clause, vector in zip(clauses, vectors, strict=True):
        distance = PlaybookEmbedding.embedding.cosine_distance(vector)
        rows = db.execute(
            select(PlaybookEmbedding.rule_id, distance)
            .join(PlaybookRule)
            .where(PlaybookRule.active)
            .order_by(distance)
        ).all()
        similarity = {rule_id: 1 - d for rule_id, d in rows}
        semantic = {r for r, _ in rows[:SEMANTIC_TOP_K] if similarity[r] >= MIN_SIMILARITY}

        merged = []
        for rule in rules:
            structured = _structured_match(clause, rule)
            if structured or rule.rule_id in semantic:
                merged.append(
                    RetrievedRule(
                        rule_id=rule.rule_id,
                        version=rule.version,
                        rule_name=rule.rule_name,
                        category=rule.category,
                        description=rule.description,
                        condition=rule.condition,
                        severity=rule.severity,
                        structured=structured,
                        semantic=rule.rule_id in semantic,
                        similarity=round(similarity.get(rule.rule_id, 0.0), 3),
                    )
                )
        # Structured matches first, then by similarity.
        merged.sort(key=lambda r: (not r.structured, -r.similarity))
        results[clause.clause_ref] = merged
    return results
