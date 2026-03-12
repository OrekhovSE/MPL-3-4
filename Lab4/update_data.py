from __future__ import annotations

import argparse
import logging
from pathlib import Path

from db import create_engine_with_settings, create_tables
from downloader import download_new_excels
from loader import load_trades_to_db
from logging_utils import configure_logging
from parser import parse_excel_files
from settings import DATA_RAW_DIR, LOGS_DIR


LOGGER = logging.getLogger(__name__)


def _collect_local_excels(raw_dir: Path) -> list[Path]:
    return sorted(
        [
            file_path
            for file_path in raw_dir.glob("*")
            if file_path.is_file() and file_path.suffix.lower() in {".xls", ".xlsx"}
        ]
    )


def run_pipeline(all_local: bool = False) -> tuple[int, int, int]:
    engine = create_engine_with_settings()
    create_tables(engine)

    if all_local:
        files = _collect_local_excels(DATA_RAW_DIR)
        LOGGER.info("Найдено локальных Excel-файлов: %s", len(files))
    else:
        files = download_new_excels()
        LOGGER.info("Скачано новых Excel-файлов: %s", len(files))

    if not files:
        return 0, 0, 0

    parsed = parse_excel_files(files)
    parsed_rows = len(parsed)
    if parsed_rows == 0:
        return len(files), 0, 0

    loaded_rows = load_trades_to_db(parsed, engine)
    return len(files), parsed_rows, loaded_rows


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Скачать, распарсить и загрузить данные торгов нефтепродуктами СПбМТСБ в PostgreSQL.",
    )
    parser.add_argument(
        "--all-local",
        action="store_true",
        help="Не скачивать из сети, а загрузить все .xls/.xlsx из data/raw.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    configure_logging(LOGS_DIR / "update.log")

    try:
        files_count, parsed_count, loaded_count = run_pipeline(all_local=args.all_local)
        LOGGER.info(
            "Готово: файлов=%s, распарсено строк=%s, записано строк=%s",
            files_count,
            parsed_count,
            loaded_count,
        )
        print(f"Готово: файлов={files_count}, распарсено строк={parsed_count}, записано строк={loaded_count}")
        return 0
    except Exception as exc:
        LOGGER.exception("Ошибка обновления данных.")
        print(f"Ошибка обновления данных: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
