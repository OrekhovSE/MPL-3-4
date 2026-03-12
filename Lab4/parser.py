from __future__ import annotations

from datetime import date
import hashlib
import logging
from pathlib import Path
import re
from typing import Iterable

import pandas as pd


LOGGER = logging.getLogger(__name__)

PARSE_MONTHLY_STATS = False

TARGET_COLUMNS = [
    "КодИнструмента",
    "НаименованиеИнструмента",
    "БазисПоставки",
    "ОбъемДоговоровЕИ",
    "ОбъемДоговоровРуб",
    "ИзмРынРуб",
    "ИзмРынПроц",
    "МинЦена",
    "СреднЦена",
    "МаксЦена",
    "РынЦена",
    "ЛучшПредложение",
    "ЛучшСпрос",
    "КоличествоДоговоров",
    "Дата",
    "Товар",
]

NUMERIC_COLUMNS = [
    "ОбъемДоговоровЕИ",
    "ОбъемДоговоровРуб",
    "ИзмРынРуб",
    "ИзмРынПроц",
    "МинЦена",
    "СреднЦена",
    "МаксЦена",
    "РынЦена",
    "ЛучшПредложение",
    "ЛучшСпрос",
]


def _normalize_key(raw: object) -> str:
    text = str(raw or "").strip().lower()
    text = text.replace("ё", "е")
    text = text.replace("%", "проц")
    text = text.replace("\n", " ").replace("\r", " ").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^a-zа-я0-9]+", "", text)
    return text


ALIAS_TO_TARGET = {
    "кодинструмента": "КодИнструмента",
    "кодинстр": "КодИнструмента",
    "инструменткод": "КодИнструмента",
    "наименованиеинструмента": "НаименованиеИнструмента",
    "инструмент": "НаименованиеИнструмента",
    "базиспоставки": "БазисПоставки",
    "базис": "БазисПоставки",
    "объемдоговоровеи": "ОбъемДоговоровЕИ",
    "объемдоговороведизм": "ОбъемДоговоровЕИ",
    "объемдоговороввединицахизмерения": "ОбъемДоговоровЕИ",
    "обьемдоговоровединицахизмерения": "ОбъемДоговоровЕИ",
    "обьемдоговороввединицахизмерения": "ОбъемДоговоровЕИ",
    "обьемдоговороведизм": "ОбъемДоговоровЕИ",
    "объемдоговоровруб": "ОбъемДоговоровРуб",
    "объемдоговоровврублях": "ОбъемДоговоровРуб",
    "обьемдоговоровруб": "ОбъемДоговоровРуб",
    "обьемдоговоровврублях": "ОбъемДоговоровРуб",
    "измрынруб": "ИзмРынРуб",
    "изменениерынкаруб": "ИзмРынРуб",
    "измрынпроц": "ИзмРынПроц",
    "изменениерынкапроц": "ИзмРынПроц",
    "изменениерыночнойценыкценепредыдущегодняруб": "ИзмРынРуб",
    "изменениерыночнойценыкценепредыдущегодняпроц": "ИзмРынПроц",
    "минцена": "МинЦена",
    "среднцена": "СреднЦена",
    "средняяцена": "СреднЦена",
    "максцена": "МаксЦена",
    "рынцена": "РынЦена",
    "рыночнаяцена": "РынЦена",
    "ценазаединицуизмерениярубминимальная": "МинЦена",
    "ценазаединицуизмерениярубсредневзвешенная": "СреднЦена",
    "ценазаединицуизмерениярубмаксимальная": "МаксЦена",
    "ценазаединицуизмерениярубрыночная": "РынЦена",
    "ценавзаявкахзаединицуизмерениялучшеепредложение": "ЛучшПредложение",
    "ценавзаявкахзаединицуизмерениялучшийспрос": "ЛучшСпрос",
    "лучшпредложение": "ЛучшПредложение",
    "лучшеепредложение": "ЛучшПредложение",
    "лучшспрос": "ЛучшСпрос",
    "лучшийспрос": "ЛучшСпрос",
    "количестводоговоров": "КоличествоДоговоров",
    "количестводоговоровшт": "КоличествоДоговоров",
    "дата": "Дата",
    "дататоргов": "Дата",
    "товар": "Товар",
    "группатовара": "Товар",
    "кодбиржевоготовара": "КодИнструмента",
    "наименованиебиржевоготовара": "НаименованиеИнструмента",
    "объемсделоквтоннах": "ОбъемДоговоровЕИ",
    "объемсделокврублях": "ОбъемДоговоровРуб",
    "изменениеценыкценепредыдущегодняруб": "ИзмРынРуб",
    "изменениеценыкценепредыдущегодняпроц": "ИзмРынПроц",
    "ценасделкизаоднутоннурубминимальная": "МинЦена",
    "ценасделкизаоднутоннурубмаксимальная": "МаксЦена",
    "ценасделкизаоднутоннурубсредневзвешенная": "СреднЦена",
    "ценазаявкизаоднутоннурублучшеепредложение": "ЛучшПредложение",
    "ценазаявкизаоднутоннурублучшийспрос": "ЛучшСпрос",
    "колвосделокшт": "КоличествоДоговоров",
}


def _parse_number(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "-", "–"}:
        return None
    text = text.replace("\xa0", "").replace(" ", "").replace("%", "")
    text = text.replace(",", ".")
    text = re.sub(r"[^0-9.\-]+", "", text)
    if text in {"", "-", "."}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_int(value: object) -> int | None:
    number = _parse_number(value)
    return None if number is None else int(round(number))


def _clean_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none"}:
        return ""
    return text


def _is_header_like_row(code: object, name: object, basis: object) -> bool:
    values = [code, name, basis]
    normalized = {_normalize_key(v) for v in values if v}
    if not normalized:
        return False
    hits = sum(1 for key in normalized if key in ALIAS_TO_TARGET)
    return hits >= 2


def _derive_product(text: object) -> str:
    raw = _clean_text(text)
    if not raw:
        return "Неизвестно"
    comma_match = re.search(r",\s*[А-Яа-я]", raw)
    trimmed = raw[: comma_match.start()] if comma_match else raw
    trimmed = trimmed.strip()
    trimmed = re.sub(r"\s+(ГОСТ|ТУ|СТО|ОСТ)\s+.*$", "", trimmed, flags=re.IGNORECASE).strip()
    match = re.match(r"^(?P<base>[^()]+?)\s*\((?P<qual>[^)]+)\)", trimmed)
    if match:
        candidate = f"{match.group('base').strip()} ({match.group('qual').strip()})"
        return candidate[:256]
    return (trimmed or raw)[:256]


def _extract_date_from_filename(file_path: Path) -> date | None:
    name = file_path.stem
    patterns = [
        r"(?P<d>\d{2})[.\-_](?P<m>\d{2})[.\-_](?P<y>\d{4})",
        r"(?P<y>\d{4})[.\-_](?P<m>\d{2})[.\-_](?P<d>\d{2})",
        r"(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})",
    ]
    for pattern in patterns:
        match = re.search(pattern, name)
        if not match:
            continue
        try:
            return date(
                int(match.group("y")),
                int(match.group("m")),
                int(match.group("d")),
            )
        except ValueError:
            continue
    return None


def _find_header_row(sheet_df: pd.DataFrame) -> int | None:
    max_scan = min(len(sheet_df), 40)
    best_index: int | None = None
    best_score = 0
    for idx in range(max_scan):
        normalized = [_normalize_key(v) for v in sheet_df.iloc[idx].tolist()]
        score = sum(1 for key in normalized if key in ALIAS_TO_TARGET)
        if score > best_score:
            best_score = score
            best_index = idx
    return best_index if best_score >= 5 else None


def _merge_header_rows(base: list[object], sub: list[object]) -> list[str]:
    merged: list[str] = []
    current_group = ""
    max_len = max(len(base), len(sub))
    for idx in range(max_len):
        base_val = str(base[idx]).strip() if idx < len(base) else ""
        sub_val = str(sub[idx]).strip() if idx < len(sub) else ""
        if base_val:
            current_group = base_val
        if sub_val:
            merged.append(f"{current_group} {sub_val}".strip())
        else:
            merged.append(current_group or base_val)
    return merged


def _normalize_daily_sheet(sheet_df: pd.DataFrame, file_date: date | None) -> pd.DataFrame:
    header_row = _find_header_row(sheet_df)
    if header_row is None:
        return _normalize_daily_sheet_fallback(sheet_df, file_date)

    header_values = [str(v).strip() for v in sheet_df.iloc[header_row].tolist()]
    data_start = header_row + 1
    if header_row + 1 < len(sheet_df):
        sub_header_values = [str(v).strip() for v in sheet_df.iloc[header_row + 1].tolist()]
        if any(sub_header_values):
            header_values = _merge_header_rows(header_values, sub_header_values)
            data_start = header_row + 2
    data = sheet_df.iloc[data_start:].copy()
    data.columns = header_values
    data = data.dropna(how="all")

    rename_map: dict[str, str] = {}
    for column in data.columns:
        normalized = _normalize_key(column)
        target = ALIAS_TO_TARGET.get(normalized)
        if target and target not in rename_map.values():
            rename_map[column] = target
    data = data.rename(columns=rename_map)

    required = {"КодИнструмента", "НаименованиеИнструмента", "БазисПоставки"}
    if not required.issubset(set(data.columns)):
        return _normalize_daily_sheet_fallback(sheet_df, file_date)

    rows = pd.DataFrame(index=data.index)
    for column in TARGET_COLUMNS:
        rows[column] = data[column] if column in data.columns else None

    for column in NUMERIC_COLUMNS:
        rows[column] = rows[column].map(_parse_number)
    rows["КоличествоДоговоров"] = rows["КоличествоДоговоров"].map(_parse_int)

    parsed_dates = pd.to_datetime(rows["Дата"], errors="coerce", dayfirst=True).dt.date
    if file_date is not None:
        parsed_dates = parsed_dates.fillna(file_date)
    rows["Дата"] = parsed_dates

    rows["КодИнструмента"] = rows["КодИнструмента"].map(_clean_text)
    rows["НаименованиеИнструмента"] = rows["НаименованиеИнструмента"].map(_clean_text)
    rows["БазисПоставки"] = rows["БазисПоставки"].map(_clean_text)

    skip_codes = {"код инструмента", "итого", "итого:", "итого;"}
    rows = rows[~rows["КодИнструмента"].str.strip().str.lower().isin(skip_codes)]
    rows = rows[
        ~rows.apply(
            lambda row: _is_header_like_row(
                row[TARGET_COLUMNS[0]],
                row[TARGET_COLUMNS[1]],
                row[TARGET_COLUMNS[2]],
            ),
            axis=1,
        )
    ]

    rows["Товар"] = rows["НаименованиеИнструмента"].map(_derive_product)
    rows["Товар"] = rows["Товар"].map(_clean_text).str.slice(0, 256)

    valid = (
        rows["КодИнструмента"].astype(bool)
        & rows["НаименованиеИнструмента"].astype(bool)
        & rows["БазисПоставки"].astype(bool)
        & rows["Дата"].notna()
    )
    return rows.loc[valid, TARGET_COLUMNS].reset_index(drop=True)


def _normalize_daily_sheet_fallback(
    sheet_df: pd.DataFrame,
    file_date: date | None,
) -> pd.DataFrame:
    if sheet_df.empty or sheet_df.shape[1] < 10:
        return pd.DataFrame(columns=TARGET_COLUMNS)

    records: list[dict[str, object]] = []
    for _, row in sheet_df.iterrows():
        code = _clean_text(row.iloc[1] if len(row) > 1 else None)
        name = _clean_text(row.iloc[2] if len(row) > 2 else None)
        basis = _clean_text(row.iloc[3] if len(row) > 3 else None)
        if not code or not name or not basis:
            continue
        if _is_header_like_row(code, name, basis):
            continue

        code_lower = code.strip().lower()
        if code_lower in {"код инструмента", "итого", "итого:", "итого;"}:
            continue
        if code_lower.startswith("секция") or code_lower.startswith("единица"):
            continue

        record = {
            "КодИнструмента": code,
            "НаименованиеИнструмента": name,
            "БазисПоставки": basis,
            "ОбъемДоговоровЕИ": _parse_number(row.iloc[4] if len(row) > 4 else None),
            "ОбъемДоговоровРуб": _parse_number(row.iloc[5] if len(row) > 5 else None),
            "ИзмРынРуб": _parse_number(row.iloc[6] if len(row) > 6 else None),
            "ИзмРынПроц": _parse_number(row.iloc[7] if len(row) > 7 else None),
            "МинЦена": _parse_number(row.iloc[8] if len(row) > 8 else None),
            "СреднЦена": _parse_number(row.iloc[9] if len(row) > 9 else None),
            "МаксЦена": _parse_number(row.iloc[10] if len(row) > 10 else None),
            "РынЦена": _parse_number(row.iloc[11] if len(row) > 11 else None),
            "ЛучшПредложение": _parse_number(row.iloc[12] if len(row) > 12 else None),
            "ЛучшСпрос": _parse_number(row.iloc[13] if len(row) > 13 else None),
            "КоличествоДоговоров": _parse_int(row.iloc[14] if len(row) > 14 else None),
            "Дата": file_date,
            "Товар": _derive_product(name),
        }
        if record["Дата"] is None:
            continue
        records.append(record)

    if not records:
        return pd.DataFrame(columns=TARGET_COLUMNS)
    return pd.DataFrame.from_records(records, columns=TARGET_COLUMNS)


def _extract_section_name(header: str) -> str:
    text = " ".join(str(header).split())
    if not text:
        return "Неизвестная секция"
    if "во всех секциях" in text.lower():
        return "Все секции"
    match = re.search(r"[Сс]екци[ия]\s+\"([^\"]+)\"", text)
    if match:
        return match.group(1).strip()
    match = re.search(r"[Сс]екци[ия]\s+«([^»]+)»", text)
    if match:
        return match.group(1).strip()
    if "срочного рынка" in text.lower():
        return "Срочный рынок"
    return text[:128]


def _try_year_month(year_val: object, month_val: object) -> tuple[int, int] | None:
    year = _parse_int(year_val)
    month = _parse_int(month_val)
    if year is None or month is None:
        return None
    if year < 2000 or year > 2100 or month < 1 or month > 12:
        return None
    return year, month


def _extract_monthly_ei_map(sheet_df: pd.DataFrame) -> dict[tuple[int, int, str], float]:
    if sheet_df.empty:
        return {}
    header = [str(v).strip() for v in sheet_df.iloc[0].tolist()]
    section_columns: dict[int, str] = {}
    for idx, col_name in enumerate(header):
        if idx < 3:
            continue
        section = _extract_section_name(col_name)
        if section:
            section_columns[idx] = section

    result: dict[tuple[int, int, str], float] = {}
    for row_idx in range(1, len(sheet_df)):
        row = sheet_df.iloc[row_idx].tolist()
        ym = _try_year_month(row[0], row[1] if len(row) > 1 else None)
        if ym is None:
            continue
        year, month = ym
        for col_idx, section in section_columns.items():
            if col_idx >= len(row):
                continue
            value = _parse_number(row[col_idx])
            if value is None:
                continue
            key = (year, month, section)
            result[key] = result.get(key, 0.0) + value
    return result


def _monthly_code(section: str) -> str:
    digest = hashlib.sha1(section.encode("utf-8")).hexdigest()[:12]
    return f"MSTAT_{digest}"


def _parse_monthly_contracts_sheet(
    sheet_df: pd.DataFrame,
    ei_map: dict[tuple[int, int, str], float],
) -> pd.DataFrame:
    if sheet_df.empty:
        return pd.DataFrame(columns=TARGET_COLUMNS)

    header = [str(v).strip() for v in sheet_df.iloc[0].tolist()]
    metric_columns: dict[int, tuple[str, str]] = {}
    for idx, col_name in enumerate(header):
        lower = col_name.lower()
        if "количество заключенных договоров" in lower:
            metric_columns[idx] = ("contracts", _extract_section_name(col_name))
        elif "объем заключенных договоров" in lower:
            metric_columns[idx] = ("rub", _extract_section_name(col_name))

    rows_map: dict[tuple[int, int, str], dict[str, float | int | None]] = {}
    for row_idx in range(1, len(sheet_df)):
        row = sheet_df.iloc[row_idx].tolist()
        ym = _try_year_month(row[0], row[1] if len(row) > 1 else None)
        if ym is None:
            continue
        year, month = ym
        for col_idx, (metric, section) in metric_columns.items():
            if col_idx >= len(row):
                continue
            value = _parse_number(row[col_idx])
            if value is None:
                continue
            key = (year, month, section)
            state = rows_map.setdefault(key, {"contracts": None, "rub": None})
            if metric == "contracts":
                state["contracts"] = int(round(value))
            else:
                state["rub"] = value

    out_rows: list[dict[str, object]] = []
    for (year, month, section), metrics in rows_map.items():
        if metrics["contracts"] is None and metrics["rub"] is None:
            continue
        out_rows.append(
            {
                "КодИнструмента": _monthly_code(section),
                "НаименованиеИнструмента": f"Ежемесячная статистика: {section}",
                "БазисПоставки": "SPIMEX_MONTHLY",
                "ОбъемДоговоровЕИ": ei_map.get((year, month, section)),
                "ОбъемДоговоровРуб": metrics["rub"],
                "ИзмРынРуб": None,
                "ИзмРынПроц": None,
                "МинЦена": None,
                "СреднЦена": None,
                "МаксЦена": None,
                "РынЦена": None,
                "ЛучшПредложение": None,
                "ЛучшСпрос": None,
                "КоличествоДоговоров": metrics["contracts"],
                "Дата": date(year, month, 1),
                "Товар": section[:256] if section else "Ежемесячная статистика",
            }
        )

    if not out_rows:
        return pd.DataFrame(columns=TARGET_COLUMNS)
    return pd.DataFrame(out_rows, columns=TARGET_COLUMNS)


def _parse_monthly_workbook(raw_sheets: dict[str, pd.DataFrame]) -> pd.DataFrame:
    if not PARSE_MONTHLY_STATS:
        return pd.DataFrame(columns=TARGET_COLUMNS)

    monthly_contracts_sheet: pd.DataFrame | None = None
    monthly_ei_sheet: pd.DataFrame | None = None

    for sheet_name, sheet_df in raw_sheets.items():
        normalized = _normalize_key(sheet_name)
        if "количествоиобъемдоговоров" in normalized:
            monthly_contracts_sheet = sheet_df
        elif "объемыдоговоровведизмерения" in normalized:
            monthly_ei_sheet = sheet_df

    if monthly_contracts_sheet is None:
        return pd.DataFrame(columns=TARGET_COLUMNS)

    ei_map = _extract_monthly_ei_map(monthly_ei_sheet) if monthly_ei_sheet is not None else {}
    return _parse_monthly_contracts_sheet(monthly_contracts_sheet, ei_map)


def parse_excel_file(file_path: Path) -> pd.DataFrame:
    file_date = _extract_date_from_filename(file_path)
    engine_name = "xlrd" if file_path.suffix.lower() == ".xls" else "openpyxl"
    try:
        workbook = pd.ExcelFile(file_path, engine=engine_name)
    except Exception as exc:
        LOGGER.error("Не удалось открыть Excel-файл %s: %s", file_path, exc)
        return pd.DataFrame(columns=[*TARGET_COLUMNS, "source_file"])

    daily_frames: list[pd.DataFrame] = []
    raw_sheets: dict[str, pd.DataFrame] = {}
    for sheet_name in workbook.sheet_names:
        try:
            raw_sheet = pd.read_excel(
                file_path,
                sheet_name=sheet_name,
                header=None,
                dtype=object,
                engine=engine_name,
            )
            raw_sheets[sheet_name] = raw_sheet
            daily = _normalize_daily_sheet(raw_sheet, file_date=file_date)
            if not daily.empty:
                daily_frames.append(daily)
        except Exception as exc:
            LOGGER.error("Ошибка парсинга листа файл=%s лист=%s: %s", file_path.name, sheet_name, exc)

    if daily_frames:
        result = pd.concat(daily_frames, ignore_index=True).drop_duplicates()
    else:
        result = _parse_monthly_workbook(raw_sheets)
        if result.empty and not PARSE_MONTHLY_STATS:
            LOGGER.info("Пропущен файл (не распознан дневной формат): %s", file_path.name)
            return pd.DataFrame(columns=[*TARGET_COLUMNS, "source_file"])

    if result.empty:
        return pd.DataFrame(columns=[*TARGET_COLUMNS, "source_file"])

    result["source_file"] = file_path.name
    return result


def parse_excel_files(file_paths: Iterable[Path]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for file_path in file_paths:
        parsed = parse_excel_file(file_path)
        if not parsed.empty:
            frames.append(parsed)

    if not frames:
        return pd.DataFrame(columns=[*TARGET_COLUMNS, "source_file"])

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.drop_duplicates(
        subset=["КодИнструмента", "БазисПоставки", "Дата", "source_file"],
        keep="last",
    )
    return combined
