from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://app_user:app_user@localhost:5432/warranty"

    jwt_secret: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 60

    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dim: int = 384

    # Kosong = jawaban template. DeepSeek: LLM_BASE_URL=https://api.deepseek.com
    # dan LLM_MODEL=deepseek-flash (nama lama deepseek-chat sudah dihentikan).
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = "https://api.openai.com/v1"

    # Pencarian web lewat Tavily. Kosong = fitur web mati (jawaban dari arsip saja).
    tavily_api_key: str = ""
    web_search_enabled: bool = True
    web_search_max_results: int = 5

    # Karakter asisten. Default: Hiyori, avatar bawaan stage-web AIRI.
    # Alternatif: /static/live2d/haru/haru_greeter_t03.model3.json (sample Live2D Haru).
    assistant_name: str = "Airi"
    assistant_avatar: str = "/static/live2d/hiyori/runtime/hiyori_free_t08.model3.json"

    data_dir: str = "/data"
    domain: str = "localhost"
    seed_password: str = ""

    @property
    def receipts_dir(self) -> Path:
        return Path(self.data_dir) / "receipts"

    @property
    def secure_cookies(self) -> bool:
        # Cookie Secure tidak terkirim lewat http://localhost, jadi matikan saat lokal.
        return self.domain not in ("localhost", "127.0.0.1", "")

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key and self.llm_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
