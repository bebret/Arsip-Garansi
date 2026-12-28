import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from chunking import MAX_CHUNK_CHARS, build_chunks  # noqa: E402


def row(**overrides):
    base = {
        "name": "Laptop Asus ZenBook 14",
        "brand": "Asus",
        "store": "Tokopedia",
        "terms_text": None,
        "notes": None,
    }
    base.update(overrides)
    return base


def test_identity_chunk_contains_name_brand_store():
    chunks = build_chunks(row())
    assert chunks == ["Laptop Asus ZenBook 14 Asus Tokopedia"]


def test_notes_folded_into_identity_chunk():
    chunks = build_chunks(row(notes="Ada di kamar kos."))
    assert chunks[0] == "Laptop Asus ZenBook 14 Asus Tokopedia Ada di kamar kos."
    assert len(chunks) == 1


def test_paragraphs_split_by_blank_line():
    chunks = build_chunks(
        row(terms_text="Garansi 24 bulan.\n\nLayar retak tidak ditanggung.\n\nKlaim butuh struk.")
    )
    assert chunks[0].startswith("Laptop Asus")
    assert len(chunks) == 2  # identitas + paragraf yang muat digabung
    assert "Layar retak" in chunks[1]


def test_long_text_respects_max_chars():
    long_paragraph = " ".join(["garansi"] * 400)
    chunks = build_chunks(row(terms_text=long_paragraph))
    assert all(len(chunk) <= MAX_CHUNK_CHARS for chunk in chunks)
    assert len(chunks) > 1


def test_identical_chunk_not_repeated():
    # Teks identitas yang sama persis dengan baris syarat tidak di-embed dua kali.
    chunks = build_chunks(row(name="Garansi 24 bulan.", brand=None, store=None, terms_text="Garansi 24 bulan."))
    assert chunks == ["Garansi 24 bulan."]


def test_manual_text_becomes_searchable_chunks():
    chunks = build_chunks(
        row(
            terms_text="Garansi 24 bulan.",
            manual_text="Baterai ditanggung 12 bulan.\n\nLayar retak tidak ditanggung.",
        )
    )
    assert any("Baterai ditanggung" in chunk for chunk in chunks)
    assert any("Layar retak" in chunk for chunk in chunks)
    assert all(len(chunk) <= MAX_CHUNK_CHARS for chunk in chunks)


def test_empty_fields_produce_no_empty_chunk():
    chunks = build_chunks(row(name="Kipas Angin", brand=None, store=None, terms_text="", notes=""))
    assert chunks == ["Kipas Angin"]
