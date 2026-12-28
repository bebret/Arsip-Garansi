"""Pemecahan teks barang menjadi chunk. Murni, tanpa dependensi DB/ML."""

import re

MAX_CHUNK_CHARS = 500


def _split_long(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    pieces: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) <= limit:
            current = candidate
        else:
            if current:
                pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def _pack_paragraphs(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        for piece in _split_long(" ".join(paragraph.split()), limit):
            candidate = f"{current} {piece}".strip()
            if len(candidate) <= limit:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return chunks


def build_chunks(row) -> list[str]:
    """Chunk pertama = identitas barang (nama, merek, toko, catatan).

    Catatan digabung ke chunk identitas, bukan chunk tersendiri: catatan pendek
    seperti "ada di kamar kos" akan menang tipis atas syarat garansi yang
    sebenarnya relevan bila di-embed sendirian.
    """
    identity = " ".join(
        part for part in [row["name"], row["brand"], row["store"], row["notes"]] if part
    ).strip()
    chunks = [identity] if identity else []
    chunks.extend(_pack_paragraphs(row.get("terms_text")))
    chunks.extend(_pack_paragraphs(row.get("manual_text")))
    seen: set[str] = set()
    unique: list[str] = []
    for chunk in chunks:
        if chunk and chunk not in seen:
            seen.add(chunk)
            unique.append(chunk)
    return unique
