import csv
import io
import logging
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import chatlog
import guardrails
from ai import websearch
from ai.answer import compose_answer
from ai.digest import build_summary, deterministic_summary
from ai.extract import ExtractUnavailable, extract_from_image, llm_enabled
from ai.retrieval import search_chunks, status_by_filter
from ai.terms import TermsUnavailable, suggest_terms
from auth import (
    COOKIE_NAME,
    CurrentUser,
    create_access_token,
    hash_password,
    optional_user,
    verify_password,
)
from config import get_settings
from db import SessionLocal, rls_session
from ratelimit import client_key, login_limiter
from routers.auth import set_auth_cookie
from schemas import ItemIn, TermsSuggestIn
from services import items as items_service
from services import receipts as receipts_service
from warranty import ALL_STATUSES, detect_status_filter, is_time_question

router = APIRouter()
templates = Jinja2Templates(directory="templates")
templates.env.filters["plain_markdown"] = guardrails.plain_markdown

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_VERSIONED_ASSETS = ("app.css", "ask.js", "items.js", "live2d/avatar.js")


def asset_version() -> str:
    """`?v=` untuk CSS/JS: browser tidak boleh memakai salinan lama setelah deploy.

    Dibaca dari mtime file, bukan angka manual, supaya lokal (volume mount) dan
    server ikut berubah begitu file diganti.
    """
    latest = 0
    for name in _VERSIONED_ASSETS:
        path = _STATIC_DIR / name
        if path.is_file():
            latest = max(latest, int(path.stat().st_mtime))
    return str(latest)


templates.env.globals["asset_v"] = asset_version
settings = get_settings()
logger = logging.getLogger("warranty.pages")


def _render(request: Request, name: str, user: CurrentUser | None, **kwargs):
    error = kwargs.pop("error_override", None) or request.query_params.get("error")
    context = {
        "request": request,
        "user": user,
        "message": request.query_params.get("msg"),
        "error": error,
        **kwargs,
    }
    return templates.TemplateResponse(request, name, context)


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _to_none(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _parse_price(value: str | None) -> int | None:
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    return int(digits) if digits else None


def _build_item(
    name: str,
    brand: str,
    store: str,
    purchase_date: str,
    warranty_months: str,
    price_idr: str,
    terms_text: str,
    notes: str,
) -> ItemIn:
    return ItemIn(
        name=name.strip(),
        brand=_to_none(brand),
        store=_to_none(store),
        purchase_date=date.fromisoformat(purchase_date),
        warranty_months=int(warranty_months),
        price_idr=_parse_price(price_idr),
        terms_text=_to_none(terms_text),
        notes=_to_none(notes),
    )


@router.get("/")
def home(user: CurrentUser | None = Depends(optional_user)):
    return _redirect("/items" if user else "/login")


@router.get("/login")
def login_page(request: Request, user: CurrentUser | None = Depends(optional_user)):
    if user:
        return _redirect("/items")
    return _render(request, "login.html", user, next=None)


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    if not login_limiter.allow(client_key(request)):
        return _render(request, "login.html", None, error_override="Terlalu banyak percobaan, coba lagi sebentar.")
    with SessionLocal() as session:
        with session.begin():
            row = session.execute(
                text("SELECT id, password_hash, display_name FROM fn_login_lookup(:email)"),
                {"email": email},
            ).first()
    if row is None or not verify_password(row.password_hash, password):
        return _render(request, "login.html", None, error_override="Email atau password salah.")
    token = create_access_token(uuid.UUID(str(row.id)))
    response = _redirect("/items")
    set_auth_cookie(response, token)
    return response


@router.get("/register")
def register_page(request: Request, user: CurrentUser | None = Depends(optional_user)):
    if user:
        return _redirect("/items")
    return _render(request, "register.html", user)


@router.post("/register")
def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    display_name: str = Form(...),
):
    if len(password) < 8:
        return _render(request, "register.html", None, error_override="Password minimal 8 karakter.")
    if not email.strip() or not display_name.strip():
        return _render(request, "register.html", None, error_override="Semua kolom wajib diisi.")
    with SessionLocal() as session:
        with session.begin():
            try:
                user_id = session.execute(
                    text("SELECT fn_register(:email, :hash, :name)"),
                    {
                        "email": email.strip().lower(),
                        "hash": hash_password(password),
                        "name": display_name.strip(),
                    },
                ).scalar_one()
            except IntegrityError:
                return _render(
                    request, "register.html", None, error_override="Email sudah terdaftar."
                )
    token = create_access_token(uuid.UUID(str(user_id)))
    response = _redirect("/items")
    set_auth_cookie(response, token)
    return response


@router.post("/logout")
def logout():
    response = _redirect("/login")
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


def _current(request: Request) -> CurrentUser | None:
    return optional_user(request)


def items_href(query: str = "", status: str | None = None, sort: str | None = None) -> str:
    """URL daftar barang dengan filter yang sedang aktif dipertahankan."""
    params = {}
    if query:
        params["q"] = query
    if status:
        params["status"] = status
    if sort and sort != items_service.DEFAULT_SORT:
        params["sort"] = sort
    return "/items" + ("?" + urlencode(params) if params else "")


@router.get("/items")
def items_page(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status"),
    q: str = "",
    sort: str = items_service.DEFAULT_SORT,
    user: CurrentUser | None = Depends(optional_user),
):
    if user is None:
        return _redirect("/login")
    if status_filter not in ALL_STATUSES:
        status_filter = None
    if sort not in items_service.SORTS:
        sort = items_service.DEFAULT_SORT
    query = q.strip()[:100]
    with rls_session(user.id) as session:
        rows = items_service.list_items(session, status_filter, query, sort)
        counts = items_service.status_counts(session)
        upcoming = items_service.next_expiry(session)
        buckets = items_service.expiry_buckets(session)
        # Ringkasan dan angka di atas selalu mencakup seluruh arsip, bukan hasil filter.
        digest_rows = rows if not (query or status_filter) else items_service.list_items(session)
    return _render(
        request,
        "items.html",
        user,
        items=rows,
        counts=counts,
        status_filter=status_filter,
        statuses=ALL_STATUSES,
        query=query,
        sort=sort,
        sort_labels=items_service.SORT_LABELS,
        items_href=items_href,
        upcoming=upcoming,
        buckets=buckets,
        max_bucket=max((b["count"] for b in buckets), default=0),
        total=sum(counts.values()),
        summary_text=deterministic_summary(digest_rows),
        llm_enabled=llm_enabled(),
    )


@router.post("/items/digest")
def items_digest(user: CurrentUser | None = Depends(optional_user)):
    """Ringkasan arsip untuk dashboard. Selalu menjawab, LLM hanya memperhalus."""
    if user is None:
        return JSONResponse({"detail": "Login diperlukan"}, status_code=401)
    with rls_session(user.id) as session:
        rows = items_service.list_items(session)
    summary, mode = build_summary(rows)
    return JSONResponse({"summary": guardrails.plain_markdown(summary), "mode": mode})


@router.get("/items/export.csv")
def items_export(user: CurrentUser | None = Depends(optional_user)):
    if user is None:
        return _redirect("/login")
    with rls_session(user.id) as session:
        rows = items_service.list_items(session)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["nama", "merek", "toko", "tanggal_beli", "garansi_bulan", "berakhir", "sisa_hari", "status", "harga_idr", "catatan"]
    )
    for item in rows:
        writer.writerow(
            [
                item["name"],
                item["brand"] or "",
                item["store"] or "",
                item["purchase_date"].isoformat(),
                item["warranty_months"],
                item["end_date"].isoformat(),
                item["days_left"],
                item["status"],
                item["price_idr"] or "",
                item["notes"] or "",
            ]
        )
    return Response(
        buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="arsip-garansi.csv"'},
    )


@router.get("/items/{item_id}/card")
def item_card(
    request: Request,
    item_id: uuid.UUID,
    user: CurrentUser | None = Depends(optional_user),
):
    """Kartu garansi siap cetak/simpan PDF (Ctrl+P), tanpa data user lain."""
    if user is None:
        return _redirect("/login")
    with rls_session(user.id) as session:
        item = items_service.get_item(session, item_id)
    if item is None:
        return _redirect("/items?error=" + quote("Barang tidak ditemukan."))
    return _render(request, "card.html", user, item=item, owner=user)


@router.post("/items")
async def items_create(
    request: Request,
    name: str = Form(...),
    brand: str = Form(""),
    store: str = Form(""),
    purchase_date: str = Form(...),
    warranty_months: str = Form("0"),
    price_idr: str = Form(""),
    terms_text: str = Form(""),
    notes: str = Form(""),
    photo: UploadFile | None = None,
    invoice: UploadFile | None = None,
    receipt: UploadFile | None = None,
    manual: UploadFile | None = None,
    user: CurrentUser | None = Depends(optional_user),
):
    if user is None:
        return _redirect("/login")
    try:
        payload = _build_item(
            name, brand, store, purchase_date, warranty_months, price_idr, terms_text, notes
        )
    except (ValidationError, ValueError):
        return _redirect("/items/new?error=" + quote("Data barang tidak valid. Cek tanggal dan durasi garansi."))
    with rls_session(user.id) as session:
        item = items_service.create_item(session, user.id, payload)
        errors = await receipts_service.store_media_for_new_item(
            session,
            user.id,
            item["id"],
            {"photo": photo, "invoice": invoice, "receipt": receipt, "manual": manual},
        )
    if errors:
        return _redirect(
            f"/items/{item['id']}?error=" + quote("Barang tersimpan. " + " ".join(errors))
        )
    return _redirect("/items?msg=" + quote(f"{payload.name} ditambahkan."))


@router.post("/items/extract")
async def item_extract(
    file: UploadFile,
    user: CurrentUser | None = Depends(optional_user),
):
    """Isi otomatis form barang dari foto barang/invoice/struk (LLM vision).

    Didefinisikan sebelum "/items/{item_id}" supaya tidak tertangkap route itu.
    """
    if user is None:
        return JSONResponse({"detail": "Login diperlukan"}, status_code=401)
    if not llm_enabled():
        return JSONResponse(
            {"detail": "Isi otomatis butuh LLM. Isi LLM_API_KEY dan LLM_MODEL di .env."},
            status_code=503,
        )
    try:
        data, _ext, media = await receipts_service.read_upload(file)
        fields = extract_from_image(data, media)
    except Exception as exc:  # HTTPException validator atau ExtractUnavailable
        detail = getattr(exc, "detail", None) or str(exc) or "Gagal membaca gambar."
        logger.info("extract gagal: %s", detail)
        code = 503 if isinstance(exc, ExtractUnavailable) else getattr(exc, "status_code", 400)
        return JSONResponse({"detail": detail}, status_code=code)
    return JSONResponse(fields)


@router.post("/items/terms-suggest")
def item_terms_suggest(
    payload: TermsSuggestIn,
    user: CurrentUser | None = Depends(optional_user),
):
    """Cari ketentuan garansi di web berdasarkan nama/merek, untuk mengisi textarea.

    Didefinisikan sebelum "/items/{item_id}" supaya tidak tertangkap route itu.
    """
    if user is None:
        return JSONResponse({"detail": "Login diperlukan"}, status_code=401)
    try:
        return JSONResponse(suggest_terms(payload.name, payload.brand or ""))
    except TermsUnavailable as exc:
        logger.info("pencarian syarat garansi gagal: %s", exc)
        return JSONResponse({"detail": str(exc)}, status_code=503)


@router.get("/items/new")
def item_new_page(request: Request, user: CurrentUser | None = Depends(optional_user)):
    if user is None:
        return _redirect("/login")
    return _render(
        request,
        "item_new.html",
        user,
        llm_enabled=llm_enabled(),
        web_search_enabled=websearch.enabled(),
    )


@router.get("/items/{item_id}")
def item_page(request: Request, item_id: uuid.UUID, user: CurrentUser | None = Depends(optional_user)):
    if user is None:
        return _redirect("/login")
    with rls_session(user.id) as session:
        item = items_service.get_item(session, item_id)
    if item is None:
        return _redirect("/items?error=" + quote("Barang tidak ditemukan."))
    return _render(
        request, "item.html", user, item=item, web_search_enabled=websearch.enabled()
    )


@router.post("/items/{item_id}")
def item_update(
    item_id: uuid.UUID,
    name: str = Form(...),
    brand: str = Form(""),
    store: str = Form(""),
    purchase_date: str = Form(...),
    warranty_months: str = Form("0"),
    price_idr: str = Form(""),
    terms_text: str = Form(""),
    notes: str = Form(""),
    user: CurrentUser | None = Depends(optional_user),
):
    if user is None:
        return _redirect("/login")
    try:
        payload = _build_item(
            name, brand, store, purchase_date, warranty_months, price_idr, terms_text, notes
        )
    except (ValidationError, ValueError):
        return _redirect(f"/items/{item_id}?error=" + quote("Data barang tidak valid."))
    with rls_session(user.id) as session:
        updated = items_service.update_item(session, item_id, payload)
    if updated is None:
        return _redirect("/items?error=" + quote("Barang tidak ditemukan."))
    return _redirect(f"/items/{item_id}?msg=" + quote("Perubahan disimpan, embedding diperbarui."))


@router.post("/items/{item_id}/delete")
def item_delete(item_id: uuid.UUID, user: CurrentUser | None = Depends(optional_user)):
    if user is None:
        return _redirect("/login")
    with rls_session(user.id) as session:
        deleted = items_service.delete_item(session, item_id)
    if not deleted:
        return _redirect("/items?error=" + quote("Barang tidak ditemukan."))
    return _redirect("/items?msg=" + quote("Barang dihapus."))


@router.post("/items/{item_id}/{kind}")
async def item_media_upload(
    item_id: uuid.UUID,
    kind: str,
    file: UploadFile,
    user: CurrentUser | None = Depends(optional_user),
):
    if user is None:
        return _redirect("/login")
    if kind not in receipts_service.KINDS:
        return _redirect("/items?error=" + quote("Jenis media tidak dikenal."))
    label = receipts_service.KIND_LABEL[kind]
    with rls_session(user.id) as session:
        try:
            await receipts_service.store_media(session, user.id, item_id, kind, file)
        except Exception as exc:  # HTTPException dari validator
            detail = getattr(exc, "detail", f"Gagal mengunggah {label.lower()}.")
            return _redirect(f"/items/{item_id}?error=" + quote(str(detail)))
    return _redirect(f"/items/{item_id}?msg=" + quote(f"{label} diunggah."))


@router.get("/items/{item_id}/{kind}-file")
def item_media_file(
    item_id: uuid.UUID, kind: str, user: CurrentUser | None = Depends(optional_user)
):
    if user is None:
        return _redirect("/login")
    if kind not in receipts_service.KINDS:
        return _redirect("/items?error=" + quote("Jenis media tidak dikenal."))
    label = receipts_service.KIND_LABEL[kind]
    with rls_session(user.id) as session:
        item = items_service.get_item(session, item_id)
        relative = receipts_service.path_for(item, kind) if item else None
    if relative is None:
        return _redirect("/items?error=" + quote(f"{label} tidak ditemukan."))
    path = receipts_service.media_abs_path(relative)
    if not path.is_file():
        return _redirect("/items?error=" + quote(f"{label} tidak ditemukan."))
    return FileResponse(path, media_type=receipts_service.media_type_for(relative))


@router.get("/ask")
def ask_page(request: Request, user: CurrentUser | None = Depends(optional_user)):
    if user is None:
        return _redirect("/login")
    return _render(
        request,
        "ask.html",
        user,
        turns=chatlog.load(request.cookies.get(chatlog.COOKIE_NAME)),
        question="",
        assistant=settings,
        web_search_enabled=websearch.enabled(),
    )


@router.post("/ask")
def ask_submit(
    request: Request,
    question: str = Form(...),
    user: CurrentUser | None = Depends(optional_user),
):
    if user is None:
        return _redirect("/login")
    question = question.strip()
    turns = chatlog.load(request.cookies.get(chatlog.COOKIE_NAME))

    # Sama seperti /api/ask: daftar status hanya untuk pertanyaan waktu/status.
    # Kalau selalu diambil, "semua barang" membuat web fallback tidak pernah jalan.
    statuses = detect_status_filter(question)
    time_question = is_time_question(question)
    with rls_session(user.id) as session:
        status_items = status_by_filter(session, statuses) if (time_question or statuses) else []
        chunks = search_chunks(session, question)

    answer, mode, web_results = compose_answer(
        question, status_items, chunks, persona_name=settings.assistant_name
    )
    logger.info(
        "ask user=%s mode=%s sources=%d question=%r",
        user.email,
        mode,
        len(status_items) + len(chunks) + len(web_results),
        question[:120],
    )

    if mode.startswith("refused"):
        sources = []
    elif mode.startswith("web"):
        sources = chatlog.make_web_sources(web_results)
    else:
        sources = chatlog.make_sources(chunks)

    turns.append(chatlog.Turn(role="user", text=guardrails.sanitize_question(question)))
    turns.append(
        chatlog.Turn(role="assistant", text=answer, mode=mode, sources=sources)
    )

    response = _render(
        request,
        "ask.html",
        user,
        turns=turns,
        question="",
        assistant=settings,
        web_search_enabled=websearch.enabled(),
    )
    response.set_cookie(
        chatlog.COOKIE_NAME,
        chatlog.dump(turns),
        max_age=60 * 60 * 6,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/ask",
    )
    return response


@router.post("/ask/clear")
def ask_clear():
    response = _redirect("/ask")
    response.delete_cookie(chatlog.COOKIE_NAME, path="/ask")
    return response
