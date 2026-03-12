from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BIGINT,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine

from settings import DBSettings


metadata = MetaData()

spimex_trades_table = Table(
    "spimex_trades",
    metadata,
    Column("id", BIGINT, primary_key=True, autoincrement=True),
    Column("КодИнструмента", String(128), nullable=False),
    Column("НаименованиеИнструмента", String(512), nullable=False),
    Column("БазисПоставки", String(256), nullable=False),
    Column("ОбъемДоговоровЕИ", Numeric(20, 4), nullable=True),
    Column("ОбъемДоговоровРуб", Numeric(20, 4), nullable=True),
    Column("ИзмРынРуб", Numeric(20, 4), nullable=True),
    Column("ИзмРынПроц", Numeric(20, 4), nullable=True),
    Column("МинЦена", Numeric(20, 4), nullable=True),
    Column("СреднЦена", Numeric(20, 4), nullable=True),
    Column("МаксЦена", Numeric(20, 4), nullable=True),
    Column("РынЦена", Numeric(20, 4), nullable=True),
    Column("ЛучшПредложение", Numeric(20, 4), nullable=True),
    Column("ЛучшСпрос", Numeric(20, 4), nullable=True),
    Column("КоличествоДоговоров", Integer, nullable=True),
    Column("Дата", Date, nullable=False),
    Column("Товар", String(256), nullable=False),
    Column("source_file", String(512), nullable=False),
    Column("loaded_at", DateTime, nullable=False, default=datetime.utcnow),
    UniqueConstraint(
        "КодИнструмента",
        "БазисПоставки",
        "Дата",
        name="uq_spimex_trade_instrument_basis_date",
    ),
)


def create_engine_with_settings(settings: DBSettings | None = None) -> Engine:
    cfg = settings or DBSettings()
    return create_engine(
        cfg.sqlalchemy_url,
        pool_pre_ping=True,
        future=True,
        connect_args={
            "connect_timeout": cfg.connect_timeout,
            "options": f"-c statement_timeout={cfg.statement_timeout_ms}",
        },
    )


def create_tables(engine: Engine) -> None:
    metadata.create_all(engine)
