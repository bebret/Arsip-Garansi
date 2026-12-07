import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from auth import CurrentUser, current_user
from db import get_db
from schemas import ItemIn, ItemOut
from services import items as items_service
from warranty import ALL_STATUSES

router = APIRouter(prefix="/api/items", tags=["items"])


@router.get("", response_model=list[ItemOut])
def list_items(
    status_filter: str | None = Query(default=None, alias="status"),
    session: Session = Depends(get_db),
):
    if status_filter and status_filter not in ALL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"status harus salah satu dari: {', '.join(ALL_STATUSES)}",
        )
    return items_service.list_items(session, status_filter)


@router.post("", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemIn,
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_db),
):
    return items_service.create_item(session, user.id, payload)


@router.get("/{item_id}", response_model=ItemOut)
def get_item(item_id: uuid.UUID, session: Session = Depends(get_db)):
    item = items_service.get_item(session, item_id)
    if item is None:
        # 404, bukan 403: RLS membuat baris user lain tidak terlihat sama sekali.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barang tidak ditemukan")
    return item


@router.put("/{item_id}", response_model=ItemOut)
def update_item(item_id: uuid.UUID, payload: ItemIn, session: Session = Depends(get_db)):
    item = items_service.update_item(session, item_id, payload)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barang tidak ditemukan")
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: uuid.UUID, session: Session = Depends(get_db)):
    if not items_service.delete_item(session, item_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barang tidak ditemukan")
