from __future__ import annotations

from dataclasses import dataclass

from lab3_assistant.domain.models import (
    QuerySuccessResult,
    TranslationResult,
)
from lab3_assistant.llm.client import SQLTranslator
from lab3_assistant.sql.executor import QueryExecutor
from lab3_assistant.sql.guardrails import (
    GuardrailResult,
    validate_and_secure_sql,
)
from lab3_assistant.sql.schema import ALLOWED_SCHEMA


@dataclass
class QuestionService:
    translator: SQLTranslator
    executor: QueryExecutor
    max_sql_attempts: int = 5
    default_limit: int = 100
    max_limit: int = 500

    def run_question(self, question: str) -> QuerySuccessResult:
        last_error: Exception | None = None

        for attempt in range(1, self.max_sql_attempts + 1):
            prompt_question = self._build_retry_prompt(question, last_error)

            try:
                translation = self._translate_question(prompt_question)
                guard_result = self._validate_sql(translation.sql)
                df = self._execute_sql(guard_result.sql)
                return QuerySuccessResult(
                    question=question,
                    mode=translation.mode,
                    explanation=translation.explanation,
                    sql=translation.sql,
                    safe_sql=guard_result.sql,
                    df=df,
                    attempts=attempt,
                )
            except Exception as exc:
                last_error = exc

        raise RuntimeError(
            f"Не удалось сформировать и выполнить корректный SQL за {self.max_sql_attempts} попыток. "
            f"Последняя ошибка: {last_error}"
        )

    def _build_retry_prompt(self, question: str, last_error: Exception | None) -> str:
        if last_error is None:
            return question

        return (
            f"{question}\n\n"
            "Предыдущий SQL был отклонен проверками или не выполнился. "
            f"Ошибка: {last_error}. "
            "Сгенерируй другой корректный SELECT-запрос."
        )

    def _translate_question(self, prompt_question: str) -> TranslationResult:
        return self.translator.translate(prompt_question)

    def _validate_sql(self, sql: str) -> GuardrailResult:
        return validate_and_secure_sql(
            sql,
            allowed_schema=ALLOWED_SCHEMA,
            default_limit=self.default_limit,
            max_limit=self.max_limit,
        )

    def _execute_sql(self, sql: str):
        return self.executor.run_select(sql)

