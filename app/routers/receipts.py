import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from auth import CurrentUser, current_user
from db import get_db
from services import items as items_service
from services import receipts as media_service

router = APIRouter(prefix="/api/items", tags=["media"])


def _check_kind(kind: str) -> None:
    if kind not in media_service.KINDS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Jenis media tidak dikenal")


@router.post("/{item_id}/{kind}", status_code=status.HTTP_201_CREATED)
async def upload_media(
    item_id: uuid.UUID,
    kind: str,
    file: UploadFile,
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_db),
):
    _check_kind(kind)
    relative = await media_service.store_media(session, user.id, item_id, kind, file)
    return {f"{kind}_path": relative}


@router.get("/{item_id}/{kind}")
def get_media(item_id: uuid.UUID, kind: str, session: Session = Depends(get_db)):
    _check_kind(kind)
    # Cek lewat koneksi ber-RLS dulu: kalau barang tak terlihat, 404.
    item = items_service.get_item(session, item_id)
    relative = media_service.path_for(item, kind) if item else None
    if relative is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{media_service.KIND_LABEL[kind]} tidak ditemukan",
        )
    path = media_service.media_abs_path(relative)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{media_service.KIND_LABEL[kind]} tidak ditemukan",
        )
    return FileResponse(
        path,
        media_type=media_service.media_type_for(relative),
        headers={"Cache-Control": "private, max-age=0, no-store"},
    )
