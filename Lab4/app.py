from __future__ import annotations

from datetime import date
from io import BytesIO

import pandas as pd
import streamlit as st
from sqlalchemy import select

from db import (
    create_engine_with_settings,
    create_tables,
    spimex_trades_table,
)
from downloader import download_new_excels
from loader import load_trades_to_db
from logging_utils import configure_logging
from parser import parse_excel_files
from settings import AppSettings, LOGS_DIR


DISPLAY_COLUMNS = [
    column.name
    for column in spimex_trades_table.columns
    if column.name not in {"id", "loaded_at"}
]

CODE_COLUMN = DISPLAY_COLUMNS[0]
PRICE_COLUMN = DISPLAY_COLUMNS[10]
DATE_COLUMN = DISPLAY_COLUMNS[14]
PRODUCT_COLUMN = DISPLAY_COLUMNS[15]


@st.cache_resource(show_spinner=False)
def get_engine():
    configure_logging(LOGS_DIR / "app.log")
    engine = create_engine_with_settings()
    create_tables(engine)
    return engine


@st.cache_data(ttl=300, show_spinner=False)
def load_data() -> pd.DataFrame:
    engine = get_engine()
    query = select(*[spimex_trades_table.c[column] for column in DISPLAY_COLUMNS])
    df = pd.read_sql_query(query, engine)
    if not df.empty:
        df[DATE_COLUMN] = pd.to_datetime(df[DATE_COLUMN]).dt.date
    return df


def run_update_pipeline_from_ui() -> tuple[int, int, int]:
    engine = get_engine()
    new_files = download_new_excels()
    if not new_files:
        return 0, 0, 0

    parsed = parse_excel_files(new_files)
    if parsed.empty:
        return len(new_files), 0, 0

    loaded = load_trades_to_db(parsed, engine)
    load_data.clear()
    return len(new_files), len(parsed), loaded


def apply_filters(
    df: pd.DataFrame,
    date_range: tuple[date, date],
    instruments: list[str],
    price_range: tuple[float, float],
    product: str,
) -> pd.DataFrame:
    filtered = df.copy()
    filtered = filtered[
        (filtered[DATE_COLUMN] >= date_range[0])
        & (filtered[DATE_COLUMN] <= date_range[1])
    ]
    if instruments:
        filtered = filtered[filtered[CODE_COLUMN].isin(instruments)]
    filtered = filtered[
        (filtered[PRICE_COLUMN].fillna(0) >= price_range[0])
        & (filtered[PRICE_COLUMN].fillna(0) <= price_range[1])
    ]
    if product != "Все":
        filtered = filtered[filtered[PRODUCT_COLUMN] == product]
    return filtered


def to_excel_bytes(df: pd.DataFrame) -> bytes:
    stream = BytesIO()
    with pd.ExcelWriter(stream, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="spimex_trades")
    stream.seek(0)
    return stream.read()


def run_auto_update_once() -> None:
    if not AppSettings().auto_update_on_start:
        return

    status = st.session_state.get("auto_update_status")
    if not st.session_state.get("auto_update_ran", False):
        with st.spinner("Автоматическое обновление данных..."):
            try:
                downloaded, parsed, loaded = run_update_pipeline_from_ui()
                if downloaded == 0:
                    status = ("info", "Автообновление: новых файлов не найдено.")
                else:
                    status = (
                        "success",
                        f"Автообновление: файлов {downloaded}, распарсено строк {parsed}, записано в БД {loaded}.",
                    )
            except Exception as exc:
                status = ("error", f"Ошибка автообновления: {exc}")
        st.session_state["auto_update_ran"] = True
        st.session_state["auto_update_status"] = status

    if not status:
        return

    kind, message = status
    if kind == "success":
        st.success(message)
    elif kind == "info":
        st.info(message)
    else:
        st.error(message)


def main() -> None:
    st.set_page_config(page_title="Торги СПбМТСБ", layout="wide")
    st.title("СПбМТСБ: нефтепродукты")
    st.caption("Скачивание Excel-отчетов, загрузка в БД, фильтрация и экспорт результатов.")

    run_auto_update_once()

    with st.sidebar:
        st.subheader("Обновление данных")
        if st.button("Скачать и загрузить данные"):
            with st.spinner("Скачивание и обработка..."):
                try:
                    downloaded, parsed, loaded = run_update_pipeline_from_ui()
                    if downloaded == 0:
                        st.info("Новых файлов не найдено.")
                    else:
                        st.success(
                            f"Файлов: {downloaded}. "
                            f"Распарсено строк: {parsed}. "
                            f"Записано в БД: {loaded}."
                        )
                except Exception as exc:
                    st.error(f"Ошибка обновления: {exc}")

    try:
        df = load_data()
    except Exception as exc:
        st.error(f"Ошибка загрузки данных из БД: {exc}")
        return

    if df.empty:
        st.warning("В базе пока нет данных. Нажмите кнопку обновления в боковой панели.")
        return

    min_date = df[DATE_COLUMN].min()
    max_date = df[DATE_COLUMN].max()
    min_price = float(df[PRICE_COLUMN].fillna(0).min())
    max_price = float(df[PRICE_COLUMN].fillna(0).max())
    instruments = sorted(df[CODE_COLUMN].dropna().astype(str).unique().tolist())
    products = sorted(df[PRODUCT_COLUMN].dropna().astype(str).unique().tolist())

    col_filters_1, col_filters_2, col_filters_3 = st.columns(3)
    with col_filters_1:
        selected_dates = st.date_input(
            "Период дат",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
            date_range = selected_dates
        else:
            date_range = (min_date, max_date)

    with col_filters_2:
        selected_instruments = st.multiselect(
            "Инструменты",
            options=instruments,
            default=[],
        )

    with col_filters_3:
        selected_product = st.selectbox("Тип товара", options=["Все", *products], index=0)

    selected_price_range = st.slider(
        "Диапазон рыночной цены",
        min_value=min_price,
        max_value=max_price if max_price > min_price else min_price + 1.0,
        value=(min_price, max_price if max_price > min_price else min_price + 1.0),
    )

    filtered = apply_filters(
        df=df,
        date_range=date_range,
        instruments=selected_instruments,
        price_range=selected_price_range,
        product=selected_product,
    )

    st.subheader("Результаты")
    sort_col_1, sort_col_2 = st.columns(2)
    with sort_col_1:
        sort_column = st.selectbox("Сортировать по", options=filtered.columns.tolist(), index=14)
    with sort_col_2:
        sort_direction = st.selectbox("Направление", options=["По возрастанию", "По убыванию"], index=1)

    ascending = sort_direction == "По возрастанию"
    filtered = filtered.sort_values(by=sort_column, ascending=ascending, kind="stable")

    st.write(f"Строк после фильтрации: **{len(filtered)}**")
    st.dataframe(filtered, use_container_width=True)

    csv_bytes = filtered.to_csv(index=False).encode("utf-8-sig")
    excel_bytes = to_excel_bytes(filtered)

    export_col_1, export_col_2 = st.columns(2)
    with export_col_1:
        st.download_button(
            "Экспорт в CSV",
            data=csv_bytes,
            file_name="spimex_filtered.csv",
            mime="text/csv",
            disabled=filtered.empty,
        )
    with export_col_2:
        st.download_button(
            "Экспорт в Excel",
            data=excel_bytes,
            file_name="spimex_filtered.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            disabled=filtered.empty,
        )


if __name__ == "__main__":
    main()
