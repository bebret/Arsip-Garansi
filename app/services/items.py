import uuid
from datetime import date

from sqlalchemy import Date, case, cast, delete, func, insert, literal_column, or_, select, update
from sqlalchemy.orm import Session

from models import items
from schemas import ItemIn
from services.ingest import reindex_item
from warranty import STATUS_AKTIF, STATUS_HABIS, STATUS_SEGERA

# Tanggal akhir = tanggal beli + N bulan; sama dengan add_months() di warranty.py.
# Postgres menambah bulan dengan pembulatan akhir bulan (31 Jan + 1 bln = 28/29 Feb),
# sama seperti make_interval(months => n) yang diminta spec.
MONTH_INTERVAL = literal_column("interval '1 month'")
END_DATE_EXPR = cast(
    items.c.purchase_date + items.c.warranty_months * MONTH_INTERVAL, Date
)
DAYS_LEFT_EXPR = END_DATE_EXPR - func.current_date()
STATUS_EXPR = case(
    (DAYS_LEFT_EXPR < 0, STATUS_HABIS),
    (DAYS_LEFT_EXPR <= 30, STATUS_SEGERA),
    else_=STATUS_AKTIF,
)

BASE_COLUMNS = [
    items.c.id,
    items.c.user_id,
    items.c.name,
    items.c.brand,
    items.c.store,
    items.c.purchase_date,
    items.c.warranty_months,
    items.c.price_idr,
    items.c.terms_text,
    items.c.manual_text,
    items.c.notes,
    items.c.receipt_path,
    items.c.photo_path,
    items.c.invoice_path,
    items.c.manual_path,
    items.c.created_at,
    items.c.updated_at,
    END_DATE_EXPR.label("end_date"),
    DAYS_LEFT_EXPR.label("days_left"),
    STATUS_EXPR.label("status"),
]

_FIELDS = (
    "id",
    "user_id",
    "name",
    "brand",
    "store",
    "purchase_date",
    "warranty_months",
    "price_idr",
    "terms_text",
    "manual_text",
    "notes",
    "receipt_path",
    "photo_path",
    "invoice_path",
    "manual_path",
    "created_at",
    "updated_at",
    "end_date",
    "days_left",
    "status",
)


def _serialize(row) -> dict:
    mapping = row._mapping
    return {field: mapping[field] for field in _FIELDS}


# Urutan yang boleh dipakai ?sort=. Kunci asing diabaikan, bukan error.
SORTS = {
    "berakhir": DAYS_LEFT_EXPR.asc(),
    "terbaru": items.c.created_at.desc(),
    "nama": func.lower(items.c.name).asc(),
    "harga": items.c.price_idr.desc().nulls_last(),
}
SORT_LABELS = {
    "berakhir": "Berakhir terdekat",
    "terbaru": "Terbaru",
    "nama": "Nama A–Z",
    "harga": "Harga tertinggi",
}
DEFAULT_SORT = "berakhir"


def _search_filter(term: str):
    pattern = f"%{term.strip()}%"
    return or_(
        items.c.name.ilike(pattern),
        items.c.brand.ilike(pattern),
        items.c.store.ilike(pattern),
        items.c.notes.ilike(pattern),
        items.c.terms_text.ilike(pattern),
    )


def list_items(
    session: Session,
    status: str | None = None,
    query: str | None = None,
    sort: str = DEFAULT_SORT,
) -> list[dict]:
    stmt = select(*BASE_COLUMNS).order_by(SORTS.get(sort, SORTS[DEFAULT_SORT]))
    if status:
        stmt = stmt.where(STATUS_EXPR == status)
    if query and query.strip():
        stmt = stmt.where(_search_filter(query))
    return [_serialize(row) for row in session.execute(stmt).all()]


def next_expiry(session: Session) -> dict | None:
    """Barang dengan akhir garansi paling dekat yang belum habis (untuk ringkasan)."""
    row = session.execute(
        select(*BASE_COLUMNS).where(DAYS_LEFT_EXPR >= 0).order_by(DAYS_LEFT_EXPR.asc()).limit(1)
    ).first()
    return _serialize(row) if row is not None else None


def expiry_buckets(session: Session, months: int = 12) -> list[dict]:
    """Jumlah barang yang garansinya berakhir tiap bulan ke depan.

    Dihitung dari query yang sudah ber-RLS, lalu dikelompokkan di Python:
    data sekecil ini tidak butuh date_trunc + generate_series.
    """
    today = date.today()
    start = date(today.year, today.month, 1)
    names = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
    buckets = []
    for offset in range(months):
        total = start.month - 1 + offset
        month = total % 12 + 1
        buckets.append(
            {
                "year": start.year + total // 12,
                "month": month,
                "label": names[month - 1],
                "count": 0,
            }
        )
    index = {(b["year"], b["month"]): b for b in buckets}
    rows = session.execute(
        select(END_DATE_EXPR.label("end_date")).where(DAYS_LEFT_EXPR >= 0)
    ).all()
    for row in rows:
        key = (row.end_date.year, row.end_date.month)
        if key in index:
            index[key]["count"] += 1
    return buckets


def status_counts(session: Session) -> dict[str, int]:
    """Jumlah barang per status, untuk ringkasan di kepala daftar."""
    rows = session.execute(
        select(STATUS_EXPR.label("status"), func.count().label("n")).group_by(STATUS_EXPR)
    ).all()
    counts = {STATUS_AKTIF: 0, STATUS_SEGERA: 0, STATUS_HABIS: 0}
    for row in rows:
        counts[row.status] = row.n
    return counts


def get_item(session: Session, item_id: uuid.UUID) -> dict | None:
    row = session.execute(select(*BASE_COLUMNS).where(items.c.id == item_id)).first()
    return _serialize(row) if row is not None else None


def create_item(session: Session, user_id: uuid.UUID, payload: ItemIn) -> dict:
    item_id = session.execute(
        insert(items).values(user_id=user_id, **payload.model_dump()).returning(items.c.id)
    ).scalar_one()
    reindex_item(session, item_id)
    session.flush()
    item = get_item(session, item_id)
    assert item is not None
    return item


def update_item(session: Session, item_id: uuid.UUID, payload: ItemIn) -> dict | None:
    updated_id = session.execute(
        update(items)
        .where(items.c.id == item_id)
        .values(updated_at=func.now(), **payload.model_dump())
        .returning(items.c.id)
    ).scalar_one_or_none()
    if updated_id is None:
        return None
    reindex_item(session, item_id)
    session.flush()
    return get_item(session, item_id)


def delete_item(session: Session, item_id: uuid.UUID) -> bool:
    deleted = session.execute(
        delete(items).where(items.c.id == item_id).returning(items.c.id)
    ).scalar_one_or_none()
    return deleted is not None


def set_media(session: Session, item_id: uuid.UUID, kind: str, path: str | None) -> bool:
    """kind: receipt | photo | invoice | manual. RLS tetap menentukan baris mana yang bisa diubah."""
    column = items.c[f"{kind}_path"]
    updated = session.execute(
        update(items)
        .where(items.c.id == item_id)
        .values({column: path, items.c.updated_at: func.now()})
        .returning(items.c.id)
    ).scalar_one_or_none()
    return updated is not None


def set_manual_text(session: Session, item_id: uuid.UUID, text: str | None) -> bool:
    """Simpan teks hasil ekstraksi PDF; dipanggil setelah unggah dokumen garansi."""
    updated = session.execute(
        update(items)
        .where(items.c.id == item_id)
        .values({items.c.manual_text: text, items.c.updated_at: func.now()})
        .returning(items.c.id)
    ).scalar_one_or_none()
    return updated is not None
