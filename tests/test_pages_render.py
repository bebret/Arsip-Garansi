import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from guardrails import plain_markdown  # noqa: E402


def test_strips_bold_and_code_markers():
    assert plain_markdown("**Laptop Asus**: masih aktif") == "Laptop Asus: masih aktif"
    assert plain_markdown("pakai `struk` asli") == "pakai struk asli"
    assert plain_markdown("__tebal__ juga") == "tebal juga"


def test_keeps_plain_text_and_snake_case():
    # Garis bawah di nama variabel/snake_case tidak boleh ikut terhapus.
    assert plain_markdown("layar_retak tidak ditanggung") == "layar_retak tidak ditanggung"
    assert plain_markdown("") == ""
    assert plain_markdown(None) == ""
