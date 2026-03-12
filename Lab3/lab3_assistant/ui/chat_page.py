from __future__ import annotations

import streamlit as st

from lab3_assistant.domain.models import (
    QueryErrorResult,
    QueryResult,
    QuerySuccessResult,
)
from lab3_assistant.llm.client import SQLTranslator
from lab3_assistant.services.question_service import QuestionService
from lab3_assistant.settings import (
    DBSettings,
    LLMSettings,
)
from lab3_assistant.sql.executor import (
    QueryExecutionError,
    QueryExecutor,
)
from lab3_assistant.sql.guardrails import GuardrailError
from lab3_assistant.sql.schema import ALLOWED_SCHEMA
from lab3_assistant.ui.charts import render_chart


HISTORY_KEY = "lab3_chat_history"

PAGE_TITLE = "Умный помощник по БД"
PAGE_HEADER = "Умный LLM-помощник для PostgreSQL"
PAGE_CAPTION = "Вопрос на естественном языке -> SQL -> график и таблица результата"

SIDEBAR_SCHEMA_TITLE = "Разрешенная схема"
SIDEBAR_EXAMPLES_TITLE = "Примеры вопросов"
CLEAR_HISTORY_BUTTON_TEXT = "Очистить историю"
CHAT_INPUT_PLACEHOLDER = "Например: выручка по регионам"

MODE_TEXT_TEMPLATE = "Режим: `{mode}`"
ATTEMPTS_TEXT_TEMPLATE = "Попыток генерации SQL: **{attempts}**"
SAFE_SQL_TEXT = "SQL после проверки безопасности:"
ROWS_TEXT_TEMPLATE = "Найдено строк: **{rows}**"
TABLE_TEXT = "Таблица результата"

ERROR_GUARDRAIL_TEMPLATE = "Запрос отклонен проверками безопасности: {error}"
ERROR_SQL_TEMPLATE = "Ошибка выполнения SQL: {error}"
ERROR_UNKNOWN_TEMPLATE = "Непредвиденная ошибка: {error}"

EXAMPLE_QUESTIONS = (
    "Покажи выручку по регионам",
    "Выручка по товарам",
    "Средняя выручка",
    "Тренд продаж по дням",
    "Топ 5 продаж по выручке",
    "Покажи продажи",
)


@st.cache_resource(show_spinner=False)
def get_executor() -> QueryExecutor:
    executor = QueryExecutor(settings=DBSettings())
    executor.check_connection()
    return executor


@st.cache_resource(show_spinner=False)
def get_translator() -> SQLTranslator:
    return SQLTranslator(settings=LLMSettings())


@st.cache_resource(show_spinner=False)
def get_question_service() -> QuestionService:
    return QuestionService(
        translator=get_translator(),
        executor=get_executor(),
        max_sql_attempts=5,
    )


def init_history() -> None:
    if HISTORY_KEY not in st.session_state:
        st.session_state[HISTORY_KEY] = []


def _to_query_result(item: object) -> QueryResult:
    if isinstance(item, (QuerySuccessResult, QueryErrorResult)):
        return item

    if isinstance(item, dict):
        status = str(item.get("status", "error"))
        if status == "success":
            return QuerySuccessResult(
                question=str(item.get("question", "")),
                mode=str(item.get("mode", "local-llm")),
                explanation=str(item.get("explanation", "")),
                sql=str(item.get("sql", "")),
                safe_sql=str(item.get("safe_sql", item.get("sql", ""))),
                df=item.get("df"),
                attempts=int(item.get("attempts", 1)),
            )
        return QueryErrorResult(
            question=str(item.get("question", "")),
            message=str(item.get("message", "Неизвестная ошибка.")),
        )

    raise TypeError(f"Неподдерживаемый тип результата: {type(item)!r}")


def render_history() -> None:
    for raw_item in st.session_state[HISTORY_KEY]:
        item = _to_query_result(raw_item)

        with st.chat_message("user"):
            st.write(item.question)

        with st.chat_message("assistant"):
            if isinstance(item, QueryErrorResult):
                st.error(item.message)
                continue

            st.write(MODE_TEXT_TEMPLATE.format(mode=item.mode))
            st.write(ATTEMPTS_TEXT_TEMPLATE.format(attempts=item.attempts))
            st.write(item.explanation)
            st.code(item.sql, language="sql")
            if item.safe_sql != item.sql:
                st.write(SAFE_SQL_TEXT)
                st.code(item.safe_sql, language="sql")

            st.write(ROWS_TEXT_TEMPLATE.format(rows=len(item.df)))
            render_chart(item.df)
            st.write(TABLE_TEXT)
            st.dataframe(item.df, use_container_width=True)


def _build_error_result(question: str, message: str) -> QueryErrorResult:
    return QueryErrorResult(question=question, message=message)


def _render_sidebar() -> None:
    with st.sidebar:
        st.subheader(SIDEBAR_SCHEMA_TITLE)
        for table, columns in ALLOWED_SCHEMA.items():
            st.code(f"{table}({', '.join(sorted(columns))})")

        st.subheader(SIDEBAR_EXAMPLES_TITLE)
        st.markdown("\n".join(f"- {question}" for question in EXAMPLE_QUESTIONS))

        if st.button(CLEAR_HISTORY_BUTTON_TEXT, use_container_width=True):
            st.session_state[HISTORY_KEY] = []
            st.rerun()


def main() -> None:
    st.set_page_config(page_title=PAGE_TITLE, layout="wide")
    st.title(PAGE_HEADER)
    st.caption(PAGE_CAPTION)

    init_history()
    _render_sidebar()
    render_history()

    question = st.chat_input(CHAT_INPUT_PLACEHOLDER)
    if not question:
        return

    try:
        result: QueryResult = get_question_service().run_question(question.strip())
    except GuardrailError as exc:
        result = _build_error_result(
            question,
            ERROR_GUARDRAIL_TEMPLATE.format(error=exc),
        )
    except QueryExecutionError as exc:
        result = _build_error_result(
            question,
            ERROR_SQL_TEMPLATE.format(error=exc),
        )
    except Exception as exc:
        result = _build_error_result(
            question,
            ERROR_UNKNOWN_TEMPLATE.format(error=exc),
        )

    st.session_state[HISTORY_KEY].append(result)
    st.rerun()

