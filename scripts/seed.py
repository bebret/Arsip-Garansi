"""Seed akun uji alice & bob + barang contoh. Dijalankan di dalam container app.

Idempoten: kalau email sudah ada, barangnya dipakai apa adanya.
"""

import os
import sys
from datetime import date, timedelta

from sqlalchemy import text

from auth import hash_password
from db import rls_session, SessionLocal
from schemas import ItemIn
from services import items as items_service
from services.ingest import reindex_item

SEED_PASSWORD = os.environ.get("SEED_PASSWORD", "")

ITEMS = {
    "alice@example.com": [
        {
            "name": "Laptop Asus ZenBook 14",
            "brand": "Asus",
            "store": "Tokopedia",
            "purchase_date": date.today() - timedelta(days=200),
            "warranty_months": 24,
            "price_idr": 14_500_000,
            "terms_text": (
                "Garansi resmi 24 bulan untuk kerusakan hardware akibat cacat produksi.\n\n"
                "Tidak ditanggung: kerusakan akibat cairan, jatuh, atau kelalaian pengguna. "
                "Layar retak karena benturan tidak termasuk garansi.\n\n"
                "Klaim memerlukan struk pembelian asli dan kartu garansi. Servis dilakukan di "
                "service center resmi Asus. Kerusakan engsel yang bukan akibat benturan ditanggung "
                "selama masa garansi."
            ),
            "notes": "Dipakai kuliah tiap hari. Sudah pernah ganti baterai di service center.",
        },
        {
            "name": "Kipas Angin Miyako",
            "brand": "Miyako",
            "store": "Electronic City",
            "purchase_date": date.today() - timedelta(days=700),
            "warranty_months": 12,
            "price_idr": 250_000,
            "terms_text": (
                "Garansi 12 bulan untuk motor dan komponen listrik.\n\n"
                "Kerusakan akibat tegangan listrik tidak stabil tidak ditanggung."
            ),
            "notes": "Ada di kamar kos.",
        },
    ],
    "bob@example.com": [
        {
            "name": "Kulkas Sharp 2 Pintu",
            "brand": "Sharp",
            "store": "Hartono Elektronik",
            "purchase_date": date.today() - timedelta(days=40),
            "warranty_months": 12,
            "price_idr": 4_200_000,
            "terms_text": (
                "Garansi 12 bulan untuk kompresor dan sistem pendingin.\n\n"
                "Tidak termasuk kerusakan akibat pemadaman listrik berulang atau banjir."
            ),
            "notes": "Garansi toko tambahan 3 bulan dari Hartono.",
        },
        {
            "name": "Sepatu Lari Nike",
            "brand": "Nike",
            "store": "Nike Official Store",
            "purchase_date": date.today() - timedelta(days=350),
            "warranty_months": 6,
            "price_idr": 1_800_000,
            "terms_text": (
                "Garansi 6 bulan untuk cacat produksi jahitan dan sol.\n\n"
                "Kerusakan akibat pemakaian normal seperti aus sol tidak ditanggung."
            ),
            "notes": "Sudah lewat garansi, hanya catatan.",
        },
    ],
}


def ensure_user(email: str, display_name: str) -> str:
    with SessionLocal() as session:
        with session.begin():
            row = session.execute(
                text("SELECT id FROM fn_login_lookup(:email)"), {"email": email}
            ).first()
            if row is not None:
                return str(row.id)
            return str(
                session.execute(
                    text("SELECT fn_register(:email, :hash, :name)"),
                    {"email": email, "hash": hash_password(SEED_PASSWORD), "name": display_name},
                ).scalar_one()
            )


def main() -> int:
    if not SEED_PASSWORD:
        print("SEED_PASSWORD kosong; isi di .env dulu.", file=sys.stderr)
        return 1

    for email, item_defs in ITEMS.items():
        display_name = email.split("@")[0].capitalize()
        user_id = ensure_user(email, display_name)
        with rls_session(user_id) as session:
            existing = items_service.list_items(session)
            if existing:
                # Idempoten, sekaligus menyegarkan embedding bila strategi
                # embedding berubah sejak data terakhir dibuat.
                for item in existing:
                    reindex_item(session, item["id"])
                print(f"[skip] {email} sudah punya {len(existing)} barang (embedding disegarkan)")
                continue
            for definition in item_defs:
                items_service.create_item(session, user_id, ItemIn(**definition))
            print(f"[seed] {email}: {len(item_defs)} barang + embedding")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
