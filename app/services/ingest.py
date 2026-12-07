import uuid

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ai.embedding import embed
from chunking import build_chunks
from models import item_chunks, items


def embedding_text(item_name: str, chunk: str) -> str:
    """Teks yang di-embed untuk sebuah chunk.

    Nama barang ditambahkan sebagai konteks dokumen supaya chunk pendek
    (mis. catatan "ada di kamar kos") tidak menang atas syarat garansi yang
    sebenarnya relevan. Isi chunk yang disimpan tetap teks aslinya.
    """
    return f"{item_name}: {chunk}"


def reindex_item(session: Session, item_id: uuid.UUID) -> None:
    """Hitung ulang seluruh chunk + embedding milik satu barang."""
    row = session.execute(select(items).where(items.c.id == item_id)).mappings().first()
    if row is None:
        return
    chunks = build_chunks(row)
    vectors = embed([embedding_text(row["name"], chunk) for chunk in chunks])
    session.execute(delete(item_chunks).where(item_chunks.c.item_id == item_id))
    if not chunks:
        return
    session.execute(
        insert(item_chunks),
        [
            {
                "item_id": item_id,
                "user_id": row["user_id"],
                "chunk_index": index,
                "content": content,
                "embedding": vector,
            }
            for index, (content, vector) in enumerate(zip(chunks, vectors, strict=True))
        ],
    )
