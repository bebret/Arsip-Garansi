import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from ai import manual  # noqa: E402


def test_clean_manual_text_keeps_paragraphs_and_limits():
    raw = "  Garansi 12 bulan.  \n\n\n\n  Baterai ditanggung.\x00  "
    assert manual.clean_manual_text(raw) == "Garansi 12 bulan.\n\nBaterai ditanggung."
    long_text = "x" * (manual.MAX_MANUAL_CHARS + 100)
    assert len(manual.clean_manual_text(long_text)) == manual.MAX_MANUAL_CHARS


def _make_pdf(text: str) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_extract_pdf_text_reads_text_layer():
    pdf = _make_pdf("Garansi resmi 12 bulan untuk baterai")
    text = manual.extract_pdf_text(pdf)
    assert "Garansi resmi 12 bulan" in text


def test_extract_pdf_text_rejects_pdf_without_text():
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)

    try:
        manual.extract_pdf_text(buffer.getvalue())
    except manual.ManualUnavailable as exc:
        assert "tidak memuat teks" in str(exc)
    else:
        raise AssertionError("PDF tanpa teks harus ditolak")
