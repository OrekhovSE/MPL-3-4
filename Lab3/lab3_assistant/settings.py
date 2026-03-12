from __future__ import annotations

from dataclasses import dataclass
import os

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class DBSettings:
    host: str = os.getenv("POSTGRES_HOST", "localhost")
    port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    user: str = os.getenv("POSTGRES_USER", "labuser")
    password: str = os.getenv("POSTGRES_PASSWORD", "labpass")
    database: str = os.getenv("POSTGRES_DB", "labdb")
    connect_timeout: int = int(os.getenv("DB_CONNECT_TIMEOUT", "5"))
    statement_timeout_ms: int = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "15000"))

    @property
    def sqlalchemy_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.database}"
        )


@dataclass(frozen=True)
class LLMSettings:
    local_llm_url: str = os.getenv("LOCAL_LLM_URL", "http://localhost:11434/api/generate")
    local_llm_model: str = os.getenv("LOCAL_LLM_MODEL", "qwen2.5:14b")
    local_llm_timeout_s: int = int(os.getenv("LOCAL_LLM_TIMEOUT_S", "120"))

