"""Ekstrak teks dari dokumen garansi PDF untuk dijadikan chunk yang bisa dicari.

Hanya PDF yang punya lapisan teks (bukan hasil scan) yang bisa diproses. PDF
hasil scan diarahkan ke unggah foto kartu garansi (fitur isi otomatis dari foto).

pypdf diimpor lazily supaya modul ini tetap bisa dipakai unit test tanpa
menginstal dependensi PDF.
"""

import io
import logging
import re

logger = logging.getLogger(__name__)

MAX_PAGES = 40
MAX_MANUAL_CHARS = 12000
MIN_TEXT_CHARS = 20


class ManualUnavailable(RuntimeError):
    """PDF tidak bisa dibaca / tidak ada teks; endpoint menerjemahkan jadi 422."""


def clean_manual_text(text: str) -> str:
    """Rapikan teks hasil ekstraksi PDF tanpa merusak struktur paragraf."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text or "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = "\n".join(line.strip() for line in cleaned.splitlines())
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned[:MAX_MANUAL_CHARS]


def extract_pdf_text(data: bytes) -> str:
    """Return teks PDF yang sudah dirapikan, atau raise ManualUnavailable."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - hanya kalau image belum rebuild
        raise ManualUnavailable("Pustaka PDF belum terpasang di server.") from exc

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ManualUnavailable("PDF terenkripsi. Hapus proteksi password lalu unggah lagi.")
        parts: list[str] = []
        for index, page in enumerate(reader.pages):
            if index >= MAX_PAGES:
                break
            try:
                text = page.extract_text() or ""
            except Exception as exc:  # halaman rusak tidak boleh menggagalkan sisanya
                logger.info("halaman %d PDF gagal diekstrak: %s", index + 1, exc)
                continue
            if text.strip():
                parts.append(text)
    except ManualUnavailable:
        raise
    except Exception as exc:
        logger.warning("gagal membaca PDF: %s", exc)
        raise ManualUnavailable("PDF tidak bisa dibaca. Pastikan file tidak rusak.") from exc

    cleaned = clean_manual_text("\n\n".join(parts))
    if len(cleaned) < MIN_TEXT_CHARS:
        raise ManualUnavailable(
            "PDF tidak memuat teks yang bisa dibaca (kemungkinan hasil scan). "
            "Ketik syarat garansi manual atau unggah foto kartu garansinya."
        )
    return cleaned
