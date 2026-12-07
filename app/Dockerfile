FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models \
    SENTENCE_TRANSFORMERS_HOME=/models

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

# Torch CPU wheel saja: image jauh lebih kecil daripada varian CUDA.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1

# Layer ML + model download: stabil, tidak batal saat requirements.txt berubah.
COPY requirements-base.txt .
RUN pip install -r requirements-base.txt

ARG EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
ENV EMBEDDING_MODEL=${EMBEDDING_MODEL}
RUN python - <<'PY'
import os
from sentence_transformers import SentenceTransformer
name = os.environ["EMBEDDING_MODEL"]
model = SentenceTransformer(name, cache_folder="/models")
dim = model.get_sentence_embedding_dimension()
print(f"[build] {name} dim={dim}")
assert dim == 384, f"EMBEDDING_DIM mismatch: model={dim}, kolom vector(384)"
PY

# Runtime memakai cache hasil build, tanpa akses jaringan.
ENV TRANSFORMERS_OFFLINE=1 \
    HF_HUB_OFFLINE=1

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
