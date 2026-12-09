import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    display_name: str = Field(min_length=1, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str


class RegisterOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ItemBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    store: str | None = Field(default=None, max_length=200)
    purchase_date: date
    warranty_months: int = Field(ge=0, le=1200)
    price_idr: int | None = Field(default=None, ge=0)
    terms_text: str | None = None
    notes: str | None = None


class ItemIn(ItemBase):
    pass


class ItemOut(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    end_date: date
    days_left: int
    status: str
    receipt_path: str | None = None
    created_at: datetime
    updated_at: datetime


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class SourceOut(BaseModel):
    item_id: uuid.UUID | None = None
    name: str
    chunk_index: int | None = None
    snippet: str
    url: str | None = None


class AskOut(BaseModel):
    answer: str
    sources: list[SourceOut]
    mode: str


class TermsSuggestIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
