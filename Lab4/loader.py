from __future__ import annotations

import logging
from typing import Any

import pandas as pd
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from db import spimex_trades_table


LOGGER = logging.getLogger(__name__)


def _as_record(row: pd.Series) -> dict[str, Any]:
    record = {}
    for key, value in row.items():
        if pd.isna(value):
            record[key] = None
        else:
            record[key] = value
    return record


def load_trades_to_db(trades_df: pd.DataFrame, engine: Engine, batch_size: int = 1000) -> int:
    if trades_df.empty:
        return 0

    rows = [_as_record(row) for _, row in trades_df.iterrows()]
    inserted_count = 0
    try:
        with engine.begin() as connection:
            for start in range(0, len(rows), batch_size):
                chunk = rows[start : start + batch_size]
                statement = insert(spimex_trades_table).values(chunk)
                statement = statement.on_conflict_do_update(
                    constraint="uq_spimex_trade_instrument_basis_date",
                    set_={
                        "НаименованиеИнструмента": statement.excluded["НаименованиеИнструмента"],
                        "ОбъемДоговоровЕИ": statement.excluded["ОбъемДоговоровЕИ"],
                        "ОбъемДоговоровРуб": statement.excluded["ОбъемДоговоровРуб"],
                        "ИзмРынРуб": statement.excluded["ИзмРынРуб"],
                        "ИзмРынПроц": statement.excluded["ИзмРынПроц"],
                        "МинЦена": statement.excluded["МинЦена"],
                        "СреднЦена": statement.excluded["СреднЦена"],
                        "МаксЦена": statement.excluded["МаксЦена"],
                        "РынЦена": statement.excluded["РынЦена"],
                        "ЛучшПредложение": statement.excluded["ЛучшПредложение"],
                        "ЛучшСпрос": statement.excluded["ЛучшСпрос"],
                        "КоличествоДоговоров": statement.excluded["КоличествоДоговоров"],
                        "Товар": statement.excluded["Товар"],
                        "source_file": statement.excluded["source_file"],
                    },
                )
                result = connection.execute(statement)
                inserted_count += result.rowcount or 0
    except SQLAlchemyError as exc:
        LOGGER.exception("Не удалось загрузить строки торгов в БД.")
        raise RuntimeError(f"Не удалось загрузить строки торгов в БД: {exc}") from exc

    return inserted_count
