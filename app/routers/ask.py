from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

import guardrails
from ai.answer import compose_answer
from ai.retrieval import search_chunks, status_by_filter
from config import get_settings
from db import get_db
from ratelimit import ask_limiter, client_key
from schemas import AskIn, AskOut, SourceOut
from warranty import detect_status_filter, is_time_question

router = APIRouter(tags=["ask"])
settings = get_settings()


@router.post("/api/ask", response_model=AskOut)
def ask(
    payload: AskIn,
    request: Request,
    session: Session = Depends(get_db),
):
    if not ask_limiter.allow(client_key(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Terlalu banyak pertanyaan"
        )

    question = guardrails.sanitize_question(payload.question)
    statuses = detect_status_filter(question)
    time_question = is_time_question(question)

    # Cabang waktu: SQL atas items (status dihitung di query).
    # Cabang makna: vector search atas syarat garansi.
    # Keduanya tetap dijalankan supaya jawaban punya konteks status + syarat.
    status_items = status_by_filter(session, statuses) if (time_question or statuses) else []
    chunks = search_chunks(session, question)

    answer, mode, web_results = compose_answer(
        question, status_items, chunks, persona_name=settings.assistant_name
    )

    # Penolakan tidak boleh membocorkan potongan data apa pun sebagai "sumber".
    if mode.startswith("refused"):
        return AskOut(answer=answer, sources=[], mode=mode)

    if mode.startswith("web"):
        sources = [
            SourceOut(name=result["title"], snippet=result["content"][:280], url=result["url"])
            for result in web_results
        ]
        return AskOut(answer=answer, sources=sources, mode=mode)

    sources: list[SourceOut] = [
        SourceOut(
            item_id=item["id"],
            name=item["name"],
            chunk_index=None,
            snippet=f"{item['status']} · berakhir {item['end_date'].isoformat()}",
        )
        for item in status_items
    ]
    seen = {(str(item["id"]), None) for item in status_items}
    for chunk in chunks:
        key = (str(chunk["item_id"]), chunk["chunk_index"])
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            SourceOut(
                item_id=chunk["item_id"],
                name=chunk["name"],
                chunk_index=chunk["chunk_index"],
                snippet=chunk["content"][:280],
            )
        )

    return AskOut(answer=answer, sources=sources, mode=mode)
