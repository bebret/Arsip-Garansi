import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from ai.embedding import get_model
from config import get_settings
from db import engine
from routers import ask, auth, items, pages, receipts

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("warranty")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Verifikasi dimensi embedding saat startup, bukan saat request pertama.
    model = get_model()
    logger.info("Embedding model siap: %s (%s dim)", settings.embedding_model, model.get_sentence_embedding_dimension())
    settings.receipts_dir.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Arsip Garansi dan Struk", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth.router)
app.include_router(auth.me_router)
app.include_router(items.router)
app.include_router(receipts.router)
app.include_router(ask.router)
app.include_router(pages.router)

# /metrics hanya untuk jaringan internal Docker; Caddy tidak mem-proxy path ini.
Instrumentator().instrument(app).expose(app, include_in_schema=False, should_gzip=True)


@app.get("/healthz", include_in_schema=False)
def healthz():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return {"status": "degraded", "database": "down"}
    return {"status": "ok", "database": "up"}
