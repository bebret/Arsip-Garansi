"""Pencarian: SQL untuk status waktu, vector search untuk makna syarat."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.embedding import embed
from models import item_chunks, items
from services.items import BASE_COLUMNS, DAYS_LEFT_EXPR, STATUS_EXPR, _serialize

TOP_K = 5

# Cosine distance di atas ini terlalu jauh untuk dianggap relevan.
MAX_DISTANCE = 0.85


def status_by_filter(session: Session, statuses: list[str] | None) -> list[dict]:
    stmt = select(*BASE_COLUMNS).order_by(DAYS_LEFT_EXPR.asc())
    if statuses:
        stmt = stmt.where(STATUS_EXPR.in_(statuses))
    return [_serialize(row) for row in session.execute(stmt).all()]


def search_chunks(session: Session, question: str, limit: int = TOP_K) -> list[dict]:
    """Vector search atas chunk milik user (RLS aktif)."""
    query_vector = embed([question])[0]
    distance = item_chunks.c.embedding.cosine_distance(query_vector).label("distance")
    stmt = (
        select(
            item_chunks.c.item_id,
            item_chunks.c.chunk_index,
            item_chunks.c.content,
            items.c.name,
            distance,
        )
        .join(items, items.c.id == item_chunks.c.item_id)
        .where(distance < MAX_DISTANCE)
        .order_by(distance)
        .limit(limit)
    )
    rows = session.execute(stmt).all()
    return [
        {
            "item_id": row.item_id,
            "name": row.name,
            "chunk_index": row.chunk_index,
            "content": row.content,
            "distance": float(row.distance),
        }
        for row in rows
    ]
