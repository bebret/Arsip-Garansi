import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from ai import terms  # noqa: E402


def test_single_paragraph_becomes_bullets_without_citations():
    raw = (
        "Garansi terbatas 1 tahun dari Apple [5]. Tidak ada reseller, agen, atau karyawan "
        "Apple yang berwenang mengubah ketentuan ini [5]. Syarat klaim: unit tidak boleh "
        "lecet atau gompal melebihi batas. Proses klaim maksimal 30 hari kerja [1]."
    )

    cleaned = terms._clean_terms(raw)
    lines = cleaned.splitlines()

    assert len(lines) >= 3
    assert all(line.startswith("• ") for line in lines)
    assert "[" not in cleaned


def test_existing_multiline_bullets_are_normalized():
    raw = "- Poin pertama.\n- Poin kedua.\n\n* Poin ketiga."

    cleaned = terms._clean_terms(raw)

    assert cleaned.splitlines() == ["• Poin pertama.", "• Poin kedua.", "• Poin ketiga."]


def test_markdown_bold_is_removed():
    cleaned = terms._clean_terms("**Garansi resmi** 12 bulan.")
    assert cleaned == "• Garansi resmi 12 bulan."


def test_with_sources_adds_one_deduplicated_block():
    result = terms._with_sources(
        "• Garansi 12 bulan.",
        [
            {"title": "A", "url": "https://a.example"},
            {"title": "B", "url": "https://b.example"},
            {"title": "A lagi", "url": "https://a.example"},
        ],
    )

    assert result.count("Sumber:") == 1
    assert result.count("https://a.example") == 1
    assert "https://b.example" in result
