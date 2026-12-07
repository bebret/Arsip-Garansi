"""Media per barang: struk, foto barang, dan invoice pembelian online.

Semua file disimpan di volume ``/data/receipts/<user_id>/<uuid>.<ext>`` dan
HANYA dikirim lewat endpoint terautentikasi. File tidak pernah dilayani sebagai
static file: RLS melindungi baris database, bukan file di disk.
"""

import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from config import get_settings
from services import items as items_service

settings = get_settings()

MAX_BYTES = 5 * 1024 * 1024

KINDS = ("receipt", "photo", "invoice")

_MAGIC = {
    "png": (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
    "jpeg": (b"\xff\xd8\xff", ".jpg", "image/jpeg"),
    "webp": (b"RIFF", ".webp", "image/webp"),
}

ALLOWED_EXT = {".png", ".jpg", ".webp"}
EXT_TO_MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}

KIND_LABEL = {
    "receipt": "Struk",
    "photo": "Foto barang",
    "invoice": "Invoice",
}


def detect_type(header: bytes) -> tuple[str, str] | None:
    """Return (ext, media_type) dari magic bytes, bukan dari client header."""
    for _name, (magic, ext, media) in _MAGIC.items():
        if header.startswith(magic):
            if _name == "webp" and not (len(header) >= 12 and header[8:12] == b"WEBP"):
                continue
            return ext, media
    return None


def save_media(user_id: uuid.UUID, data: bytes, ext: str) -> str:
    directory = settings.receipts_dir / str(user_id)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}{ext}"
    (directory / filename).write_bytes(data)
    return f"{user_id}/{filename}"


def media_abs_path(relative: str) -> Path:
    return settings.receipts_dir / relative


def media_type_for(relative: str) -> str:
    return EXT_TO_MEDIA.get(Path(relative).suffix.lower(), "application/octet-stream")


def path_for(item: dict, kind: str) -> str | None:
    return item.get(f"{kind}_path")


def _read_upload(data: bytes) -> tuple[bytes, str, str]:
    """Validasi ukuran + magic bytes. Return (data, ext, media_type)."""
    if len(data) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Ukuran maksimal 5 MB"
        )
    detected = detect_type(data[:16])
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Format harus JPEG, PNG, atau WebP",
        )
    ext, media = detected
    return data, ext, media


async def read_upload(upload: UploadFile) -> tuple[bytes, str, str]:
    """Baca + validasi upload tanpa menyimpannya (dipakai juga saat ekstraksi)."""
    return _read_upload(await upload.read(MAX_BYTES + 1))


async def store_media(
    session, user_id: uuid.UUID, item_id: uuid.UUID, kind: str, upload: UploadFile
) -> str:
    """Validasi + simpan upload. 404 kalau barang tidak terlihat oleh user (RLS)."""
    if kind not in KINDS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Jenis media tidak dikenal")
    if items_service.get_item(session, item_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barang tidak ditemukan")

    data, ext, _media = await read_upload(upload)
    relative = save_media(user_id, data, ext)
    items_service.set_media(session, item_id, kind, relative)
    return relative


async def store_media_for_new_item(
    session, user_id: uuid.UUID, item_id: uuid.UUID, uploads: dict[str, UploadFile | None]
) -> list[str]:
    """Simpan beberapa media sekaligus setelah barang dibuat dari satu form.

    Barang sudah terlanjur dibuat, jadi kegagalan satu file dilaporkan sebagai
    pesan (bisa diunggah ulang dari halaman detail), bukan menggagalkan semua.
    """
    errors: list[str] = []
    for kind, upload in uploads.items():
        if upload is None or not upload.filename:
            continue
        try:
            await store_media(session, user_id, item_id, kind, upload)
        except HTTPException as exc:
            errors.append(f"{KIND_LABEL[kind]}: {exc.detail}")
    return errors
