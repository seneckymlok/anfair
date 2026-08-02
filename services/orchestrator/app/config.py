from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from the environment (or a local .env).

    database_url must be the direct Postgres URL (service-level access). The
    orchestrator is trusted backend code: it verifies the *user's* JWT for
    identity and org membership, then performs its own writes with service-level
    database access, mirroring how the SQL functions treat service_role.
    """

    model_config = SettingsConfigDict(env_file=".env", env_prefix="ANFAIR_")

    database_url: str = "postgresql://postgres:postgres@127.0.0.1:54332/postgres"
    supabase_url: str = "http://127.0.0.1:54331"
    # LLM provider. Explicit llm_provider wins; when unset, whichever API key
    # is present decides (Gemini wins a tie). Per-role model overrides beat the
    # provider defaults in llm.DEFAULT_MODELS.
    llm_provider: Literal["anthropic", "gemini"] | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    llm_draft_model: str | None = None
    llm_fast_model: str | None = None
    # Google PageSpeed Insights key (free); without it tech_failure_grade
    # returns a null mobile_lighthouse_score with a recorded reason.
    psi_api_key: str | None = None

    # Worker tuning. Small on purpose; this queue is polled, not evented.
    worker_poll_interval_seconds: float = 2.0
    worker_batch_size: int = 5

    @property
    def jwks_url(self) -> str:
        return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
