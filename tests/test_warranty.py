import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from warranty import add_months, compute_status, detect_status_filter, is_time_question  # noqa: E402


def test_months_basic():
    assert add_months(date(2024, 1, 15), 12) == date(2025, 1, 15)


def test_months_clamp_end_of_month():
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2023, 1, 31), 1) == date(2023, 2, 28)


def test_months_across_year():
    assert add_months(date(2024, 11, 30), 3) == date(2025, 2, 28)


def test_status_aktif():
    status, days_left, end = compute_status(date(2024, 1, 1), 24, today=date(2025, 1, 1))
    assert status == "aktif"
    assert end == date(2026, 1, 1)
    assert days_left == 365


def test_status_segera_habis_boundary():
    # Berakhir tepat hari ini -> 0 hari, masuk segera_habis.
    status, days_left, _ = compute_status(date(2024, 1, 1), 12, today=date(2025, 1, 1))
    assert (status, days_left) == ("segera_habis", 0)

    # Akhir garansi 2025-02-01: 30 hari lagi masih segera_habis, 31 hari lagi aktif.
    status_30, days_30, _ = compute_status(date(2024, 2, 1), 12, today=date(2025, 1, 2))
    status_31, days_31, _ = compute_status(date(2024, 2, 1), 12, today=date(2025, 1, 1))
    assert (status_30, days_30) == ("segera_habis", 30)
    assert (status_31, days_31) == ("aktif", 31)


def test_status_habis():
    status, days_left, _ = compute_status(date(2024, 1, 1), 6, today=date(2024, 12, 1))
    assert status == "habis"
    assert days_left < 0


def test_zero_month_warranty():
    status, _, _ = compute_status(date(2024, 5, 1), 0, today=date(2024, 5, 1))
    assert status == "segera_habis"


def test_detect_status_filter():
    assert detect_status_filter("garansi apa yang masih aktif bulan ini?") == [
        "aktif",
        "segera_habis",
    ]
    assert detect_status_filter("barang yang sudah habis garansinya") == ["habis"]
    assert detect_status_filter("kalau layar retak ditanggung nggak?") is None


def test_is_time_question():
    assert is_time_question("garansi apa yang masih aktif bulan ini?")
    assert is_time_question("kapan garansi laptop habis?")
    assert not is_time_question("kalau layar retak ditanggung nggak?")
