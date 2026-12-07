"""Satu sumber kebenaran untuk status garansi.

Dipakai oleh query daftar barang, filter ?status=, dan cabang "pertanyaan waktu"
pada fitur tanya jawab.
"""

import calendar
import re
from datetime import date

STATUS_AKTIF = "aktif"
STATUS_SEGERA = "segera_habis"
STATUS_HABIS = "habis"
ALL_STATUSES = (STATUS_AKTIF, STATUS_SEGERA, STATUS_HABIS)

# Status hanya dihitung, tidak pernah disimpan: akhir = tanggal beli + N bulan.
# PostgreSQL memakai make_interval(months => n) dengan pembulatan akhir bulan
# yang sama seperti add_months() di bawah.
STATUS_ORDER = {STATUS_AKTIF: 0, STATUS_SEGERA: 1, STATUS_HABIS: 2}

_ACTIVE_PHRASES = (
    "masih aktif",
    "masih berlaku",
    "masih ada",
    "belum habis",
    "aktif",
    "bulan ini",
)
_EXPIRED_PHRASES = (
    "sudah habis",
    "yang habis",
    "kadaluarsa",
    "kedaluwarsa",
    "expired",
    "tidak berlaku",
    "tidak ditanggung karena garansi",
)
_TIME_WORDS = (
    "habis",
    "kapan",
    "bulan",
    "minggu",
    "hari",
    "tanggal",
    "berakhir",
    "sisa",
    "aktif",
    "berlaku",
    "kadaluarsa",
    "kedaluwarsa",
    "expired",
)


def add_months(day: date, months: int) -> date:
    """Tanggal + N bulan, dengan clamping akhir bulan (31 Jan + 1 bulan = 28/29 Feb)."""
    total = day.month - 1 + months
    year = day.year + total // 12
    month = total % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def compute_status(purchase_date: date, warranty_months: int, today: date | None = None):
    """Return (status, days_left, end_date)."""
    today = today or date.today()
    end_date = add_months(purchase_date, warranty_months)
    days_left = (end_date - today).days
    if days_left < 0:
        status = STATUS_HABIS
    elif days_left <= 30:
        status = STATUS_SEGERA
    else:
        status = STATUS_AKTIF
    return status, days_left, end_date


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question.lower()).strip()


def detect_status_filter(question: str) -> list[str] | None:
    """Status yang dimaksud pertanyaan, atau None kalau tidak menyaring status."""
    q = normalize(question)
    if any(phrase in q for phrase in _EXPIRED_PHRASES):
        return [STATUS_HABIS]
    if any(phrase in q for phrase in _ACTIVE_PHRASES):
        return [STATUS_AKTIF, STATUS_SEGERA]
    return None


def is_time_question(question: str) -> bool:
    q = normalize(question)
    if detect_status_filter(q) is not None:
        return True
    return any(word in q for word in _TIME_WORDS)
