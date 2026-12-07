from config import get_settings

settings = get_settings()

_model = None


def get_model():
    """Load sekali, lalu dipakai ulang. Import berat dilakukan lazily."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(settings.embedding_model, cache_folder="/models")
        dim = model.get_sentence_embedding_dimension()
        if dim != settings.embedding_dim:
            raise RuntimeError(
                f"Embedding dim mismatch: model={dim}, EMBEDDING_DIM={settings.embedding_dim}. "
                "Kolom item_chunks.embedding adalah vector(384)."
            )
        _model = model
    return _model


def embed(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors = get_model().encode(texts, normalize_embeddings=True, batch_size=16)
    return [v.tolist() for v in vectors]
