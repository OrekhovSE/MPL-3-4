from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
DATA_RAW_DIR = BASE_DIR / "data" / "raw"
LOGS_DIR = BASE_DIR / "logs"
SPIMEX_RESULTS_URL = "https://spimex.com/markets/oil_products/trades/results/"

load_dotenv(BASE_DIR / ".env")


def _parse_date_env(var_name: str) -> date | None:
    raw = os.getenv(var_name)
    if not raw:
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_bool_env(var_name: str, default: bool) -> bool:
    raw = os.getenv(var_name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


@dataclass(frozen=True)
class DBSettings:
    host: str = os.getenv("POSTGRES_HOST", "localhost")
    port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    user: str = os.getenv("POSTGRES_USER", "labuser")
    password: str = os.getenv("POSTGRES_PASSWORD", "labpass")
    database: str = os.getenv("POSTGRES_DB", "labdb")
    connect_timeout: int = int(os.getenv("DB_CONNECT_TIMEOUT", "7"))
    statement_timeout_ms: int = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "30000"))

    @property
    def sqlalchemy_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.database}"
        )


@dataclass(frozen=True)
class DownloaderSettings:
    page_url: str = os.getenv("SPIMEX_RESULTS_URL", SPIMEX_RESULTS_URL)
    request_timeout_sec: int = int(os.getenv("HTTP_TIMEOUT_SEC", "25"))
    max_retries: int = int(os.getenv("HTTP_MAX_RETRIES", "3"))
    max_pages_to_scan: int = int(os.getenv("SPIMEX_MAX_PAGES_TO_SCAN", "12"))
    user_agent: str = os.getenv(
        "SPIMEX_USER_AGENT",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/132.0.0.0 Safari/537.36",
    )
    date_from: date | None = _parse_date_env("SPIMEX_FROM_DATE")
    date_to: date = field(default_factory=lambda: _parse_date_env("SPIMEX_TO_DATE") or date.today())


@dataclass(frozen=True)
class AppSettings:
    auto_update_on_start: bool = _parse_bool_env("AUTO_UPDATE_ON_START", True)
