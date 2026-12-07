import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from chatlog import MAX_COOKIE_BYTES, Turn, dump, load  # noqa: E402


def test_dump_latin1_safe_for_llm_output():
    # Header cookie hanya latin-1; em dash dari jawaban LLM tidak boleh meledak.
    turns = [Turn(role="assistant", text="Engsel ditanggung — asal bukan benturan.", mode="llm")]
    raw = dump(turns)
    raw.encode("latin-1")
    assert load(raw)[0].text == "Engsel ditanggung — asal bukan benturan."


def test_roundtrip_keeps_sources():
    turns = [
        Turn(
            role="assistant",
            text="ok",
            mode="llm",
            sources=[{"name": "Laptop", "content": "garansi 24 bulan — resmi"}],
        )
    ]
    assert load(dump(turns))[0].sources == [
        {"name": "Laptop", "content": "garansi 24 bulan — resmi"}
    ]


def test_load_ignores_corrupt_cookie():
    assert load("bukan-json") == []
    assert load(None) == []


def test_dump_stays_under_cookie_limit():
    turns = [
        Turn(
            role="assistant",
            text="Jawaban panjang. " * 100,
            mode="llm",
            sources=[{"name": f"Barang {i}", "content": "syarat garansi " * 30} for i in range(5)],
        )
        for _ in range(12)
    ]
    raw = dump(turns)
    assert len(raw) <= MAX_COOKIE_BYTES
    assert raw.encode("latin-1")
    assert load(raw)  # masih bisa dibaca


def test_dump_single_oversized_turn_still_fits():
    raw = dump([Turn(role="assistant", text="x" * 50000, mode="llm")])
    assert len(raw) <= MAX_COOKIE_BYTES
    assert load(raw)[0].text
