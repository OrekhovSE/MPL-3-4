from __future__ import annotations

import pandas as pd
from pandas.api.types import (
    is_datetime64_any_dtype,
    is_numeric_dtype,
)
import streamlit as st


NO_CHART_TEXT = "Для этого результата построение графика пропущено."
CHART_SECTION_TITLE = "Визуализация"


def normalize_for_chart(df: pd.DataFrame) -> pd.DataFrame:
    prepared = df.copy()
    for column in prepared.columns:
        if prepared[column].dtype == "object":
            converted = pd.to_datetime(prepared[column], errors="coerce")
            if not converted.empty and converted.notna().sum() == len(prepared[column]):
                prepared[column] = converted
    return prepared


def detect_chart(prepared: pd.DataFrame) -> tuple[str, pd.DataFrame] | None:
    if prepared.empty:
        return None

    numeric_columns = [column for column in prepared.columns if is_numeric_dtype(prepared[column])]
    if not numeric_columns:
        return None

    value_column = numeric_columns[0]
    other_columns = [column for column in prepared.columns if column != value_column]
    if not other_columns:
        chart_df = prepared[[value_column]].copy()
        return ("line", chart_df)

    label_column = other_columns[0]
    chart_df = prepared[[label_column, value_column]].dropna().copy()
    if chart_df.empty:
        return None

    if is_datetime64_any_dtype(chart_df[label_column]):
        chart_df = chart_df.sort_values(label_column).set_index(label_column)
        return ("line", chart_df[[value_column]])

    chart_df = chart_df.set_index(label_column)
    return ("bar", chart_df[[value_column]])


def render_chart(df: pd.DataFrame) -> None:
    chart_info = detect_chart(normalize_for_chart(df))
    if chart_info is None:
        st.info(NO_CHART_TEXT)
        return

    chart_type, chart_df = chart_info
    st.write(CHART_SECTION_TITLE)
    if chart_type == "line":
        st.line_chart(chart_df)
    else:
        st.bar_chart(chart_df)

