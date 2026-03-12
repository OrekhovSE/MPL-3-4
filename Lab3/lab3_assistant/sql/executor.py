from __future__ import annotations

from dataclasses import dataclass
import logging

import pandas as pd
from sqlalchemy import (
    create_engine,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import (
    OperationalError,
    SQLAlchemyError,
)

from lab3_assistant.settings import DBSettings


LOGGER = logging.getLogger(__name__)


class QueryExecutionError(RuntimeError):
    """Ошибка выполнения SQL."""


@dataclass
class QueryExecutor:
    settings: DBSettings
    _engine: Engine | None = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = create_engine(
                self.settings.sqlalchemy_url,
                pool_pre_ping=True,
                future=True,
                connect_args={
                    "connect_timeout": self.settings.connect_timeout,
                    "options": f"-c statement_timeout={self.settings.statement_timeout_ms}",
                },
            )
        return self._engine

    def check_connection(self) -> None:
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except OperationalError as exc:
            LOGGER.exception("Ошибка подключения к PostgreSQL.")
            raise QueryExecutionError(f"Не удалось подключиться к PostgreSQL: {exc}") from exc
        except SQLAlchemyError as exc:
            LOGGER.exception("Ошибка проверки базы данных.")
            raise QueryExecutionError(f"Проверка базы данных завершилась ошибкой: {exc}") from exc

    def run_select(self, sql: str) -> pd.DataFrame:
        try:
            return pd.read_sql_query(text(sql), self.engine)
        except SQLAlchemyError as exc:
            LOGGER.exception("Ошибка выполнения SQL-запроса.")
            raise QueryExecutionError(f"Ошибка выполнения SQL: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

