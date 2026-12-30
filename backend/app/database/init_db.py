"""Creates the tables and loads the playbook into PostgreSQL and pgvector.

Safe to run repeatedly:  python -m app.database.init_db
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.models import Base, PlaybookEmbedding, PlaybookRule
from app.database.playbook import PLAYBOOK_RULES
from app.database.session import SessionLocal, engine
from app.retrieval.embeddings import embed_texts, embedding_model_id


def ingest_playbook(db: Session) -> int:
    """Upserts the rules and embeds the ones that changed. Returns how many were embedded."""
    for data in PLAYBOOK_RULES:
        db.merge(PlaybookRule(**data, active=True))
    db.flush()

    stale = []
    for data in PLAYBOOK_RULES:
        rule_text = f"{data['rule_name']}. {data['description']}"
        meta = {
            "model": embedding_model_id(),
            "category": data["category"],
            "rule_version": data["version"],
        }
        existing = db.get(PlaybookEmbedding, data["rule_id"])
        if not existing or existing.rule_text != rule_text or existing.meta != meta:
            stale.append((data["rule_id"], rule_text, meta))

    if stale:
        vectors = embed_texts([rule_text for _, rule_text, _ in stale])
        for (rule_id, rule_text, meta), vector in zip(stale, vectors, strict=True):
            db.merge(
                PlaybookEmbedding(rule_id=rule_id, rule_text=rule_text, embedding=vector, meta=meta)
            )
    db.commit()
    return len(stale)


def init_db() -> int:
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(connection)
    with SessionLocal() as db:
        return ingest_playbook(db)


if __name__ == "__main__":
    count = init_db()
    print(f"Tables ready. {len(PLAYBOOK_RULES)} rules loaded, {count} embedded.")
