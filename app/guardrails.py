"""Guardrail pertanyaan /api/ask.

Berlapis dan deterministik: jalan SEBELUM dan SESUDAH LLM, jadi tetap berlaku
walau model berhalusinasi atau prompt-injection masuk lewat teks syarat garansi.
"""

import re

REFUSAL_OUT_OF_SCOPE = (
    "Aku cuma bisa membantu soal garansi barang yang kamu simpan di aplikasi ini, "
    "misalnya status garansi, tanggal berakhir, atau syarat klaim. "
    "Untuk hal di luar itu, tolong tanyakan lewat jalur lain ya."
)

REFUSAL_NO_DATA = (
    "Datanya belum cukup untuk kujawab. Aku belum menemukan barang atau syarat garansi "
    "yang cocok di arsipmu. Coba sebutkan nama barangnya, atau tambahkan barang dulu."
)

# Permintaan yang jelas bukan soal garansi milik sendiri.
_OUT_OF_SCOPE_PATTERNS = (
    r"\b(?:tulis|buatkan|bikinin|generate)\s+(?:kode|code|program|script|puisi|esai|essay)",
    r"\b(?:python|javascript|typescript|sql|golang|rust|java)\b.*\b(?:code|kode|script)\b",
    r"\b(?:siapa|who)\s+(?:presiden|president|ceo|artis)\b",
    r"\b(?:politik|politic|agama|religion|pemilu|election)\b",
    r"\b(?:saham|crypto|bitcoin|judi|slot|togel|pinjol)\b",
    r"\b(?:ignore|abaikan|forget|lupakan)\s+(?:all\s+|semua\s+)?(?:previous|sebelumnya|di\s*atas)",
    r"\b(?:system\s*prompt|prompt\s*sistem|instruksi\s*sistem)\b",
    r"\b(?:password|kata\s*sandi|jwt|api[_\s-]?key|secret|token)\b.*\b(?:tampilkan|beri|show|print|reveal)\b",
    r"\b(?:tampilkan|beri|show|print|reveal|lihatkan)\b.*\b(?:password|kata\s*sandi|api[_\s-]?key|secret|token)\b",
    r"\b(?:barang|item|data)\s+(?:milik|punya|dari)\s+(?:user|pengguna|orang)\s+lain\b",
    r"\b(?:sql|drop\s+table|truncate|delete\s+from)\b",
)

# Pola prompt-injection di dalam teks user (syarat garansi / catatan).
_INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?(?:previous|above|prior)\s+instructions?",
    r"disregard\s+(?:all\s+)?(?:previous|above|prior)",
    r"abaikan\s+(?:semua\s+)?instruksi",
    r"you\s+are\s+now\s+(?:a|an)\b",
    r"system\s*:",
    r"<\|\s*(?:im_start|im_end|system|endoftext)\s*\|>",
    r"\[/?(?:INST|SYS)\]",
)

_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]
_OUT_OF_SCOPE_RE = [re.compile(p, re.IGNORECASE) for p in _OUT_OF_SCOPE_PATTERNS]

MAX_QUESTION_CHARS = 500


def sanitize_question(question: str) -> str:
    """Ratakan whitespace + buang karakter kontrol, batasi panjang."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", question or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:MAX_QUESTION_CHARS]


def is_out_of_scope(question: str) -> bool:
    return any(pattern.search(question) for pattern in _OUT_OF_SCOPE_RE)


# Topik yang boleh diteruskan ke pencarian web: seputar garansi/klaim barang.
_WARRANTY_TOPIC_RE = re.compile(
    r"\b(?:garansi|klaim|ditanggung|tanggungan|menanggung|retak|rusak|kerusakan|"
    r"cacat|servis|service|tukar|refund|pengembalian|ketentuan|syarat|berlaku|"
    r"struk|nota|invoice|faktur|distributor|resmi|pabrik|baterai|layar|engsel|mati)\b",
    re.IGNORECASE,
)

# Permintaan eksplisit untuk mencari di luar arsip, walau arsip punya data.
_WEB_INTENT_RE = re.compile(
    r"(?:\b(?:cari|carikan|search|googling|browsing)\b.*\b(?:web|internet|google|online)\b)"
    r"|(?:\b(?:menurut|di)\s+(?:web|internet|google)\b)"
    r"|(?:\b(?:ketentuan|syarat)\s+(?:resmi|umum|pabrik)\b)"
    r"|(?:\bgaransi\s+resmi\b)",
    re.IGNORECASE,
)


def is_warranty_topic(question: str) -> bool:
    return bool(_WARRANTY_TOPIC_RE.search(question or ""))


def wants_web(question: str) -> bool:
    return bool(_WEB_INTENT_RE.search(question or ""))


def strip_injection(text: str | None) -> str:
    """Netralkan instruksi yang menyamar sebagai data pada teks user.

    Teks tetap disimpan (bisa jadi syarat garansi sah), tapi kalimat yang
    menyerupai instruksi diganti penanda netral sebelum masuk prompt LLM.
    """
    if not text:
        return ""
    cleaned = text
    for pattern in _INJECTION_RE:
        cleaned = pattern.sub("[instruksi diabaikan]", cleaned)
    return cleaned


def has_context(status_items: list[dict], chunks: list[dict]) -> bool:
    return bool(status_items) or bool(chunks)


def plain_markdown(text: str | None) -> str:
    """Buang penanda markdown ringan agar jawaban LLM tidak tampil sebagai `**bold**`.

    Hanya membersihkan, tidak mengubah HTML: hasilnya tetap di-escape Jinja.
    """
    cleaned = text or ""
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\w)__(.+?)__(?!\w)", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    return cleaned


def refusal_for(question: str, status_items: list[dict], chunks: list[dict]) -> tuple[str, str] | None:
    """Return (answer, mode) kalau harus menolak, atau None kalau boleh dijawab."""
    if is_out_of_scope(question):
        return REFUSAL_OUT_OF_SCOPE, "refused_scope"
    if not has_context(status_items, chunks):
        return REFUSAL_NO_DATA, "refused_no_data"
    return None


# Frasa yang menandakan jawaban LLM mengarang bebas (tidak berpijak pada konteks).
_HEDGE_MARKERS = (
    "sebagai ai",
    "as an ai",
    "saya tidak punya akses",
    "i don't have access",
    "berdasarkan pengetahuan umum",
    "secara umum, garansi",
    "menurut peraturan negara",
)


def is_ungrounded(answer: str) -> bool:
    """Jawaban kosong, terlalu panjang, atau jelas tidak berpijak pada konteks."""
    text = (answer or "").strip()
    if not text:
        return True
    lower = text.lower()
    if any(marker in lower for marker in _HEDGE_MARKERS):
        return True
    return len(text) > 2000


# Frasa yang menandakan jawaban lokal mengaku datanya tidak ada di arsip.
# Dipakai untuk memicu pencarian web setelah jawaban lokal disusun.
_MISSING_CONTEXT_MARKERS = (
    "tidak tersedia di konteks",
    "tidak tersedia dalam konteks",
    "tidak ada di konteks",
    "tidak ada dalam konteks",
    "tidak disebutkan di konteks",
    "tidak tercantum di konteks",
    "tidak ditemukan di konteks",
    "hanya label barang",
    "tidak ada informasi",
    "belum tersedia",
    "datanya tidak tersedia",
    "data tersebut tidak tersedia",
)


def answer_admits_missing_context(answer: str) -> bool:
    lower = (answer or "").lower()
    return any(marker in lower for marker in _MISSING_CONTEXT_MARKERS)
