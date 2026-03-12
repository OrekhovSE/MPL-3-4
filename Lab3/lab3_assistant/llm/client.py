from __future__ import annotations

import json
from urllib import error as url_error
from urllib import request as url_request

from lab3_assistant.domain.models import TranslationResult
from lab3_assistant.settings import LLMSettings
from lab3_assistant.sql.schema import ALLOWED_SCHEMA


class SQLTranslator:
    def __init__(self, settings: LLMSettings) -> None:
        self._settings = settings

    def translate(self, question: str) -> TranslationResult:
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            raise ValueError("Вопрос не может быть пустым.")
        return self._translate_with_local_llm(cleaned_question)

    def _translate_with_local_llm(self, question: str) -> TranslationResult:
        schema_text = ", ".join(
            f"{table}({', '.join(sorted(columns))})"
            for table, columns in ALLOWED_SCHEMA.items()
        )
        system_prompt = (
            "Ты строгий помощник text-to-SQL для PostgreSQL. "
            "Сгенерируй ровно один SELECT-запрос и короткое пояснение. "
            f"Используй только эту схему: {schema_text}. "
            "Запрещены INSERT, UPDATE, DELETE и DDL. "
            "LIMIT должен быть не больше 200. "
            "Верни только JSON с ключами sql и explanation."
        )
        prompt = f"{system_prompt}\n\nВопрос пользователя: {question}"

        request_payload = {
            "model": self._settings.local_llm_model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
        }

        request_body = json.dumps(request_payload).encode("utf-8")
        http_request = url_request.Request(
            url=self._settings.local_llm_url,
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with url_request.urlopen(http_request, timeout=self._settings.local_llm_timeout_s) as response:
                body = response.read().decode("utf-8")
        except url_error.URLError as exc:
            raise RuntimeError(
                "Ошибка запроса к локальной LLM. Ollama не запущена."
            ) from exc

        try:
            outer_payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Локальная LLM вернула некорректный JSON.") from exc

        model_text = str(outer_payload.get("response", "")).strip()
        if not model_text:
            raise RuntimeError("Локальная LLM вернула пустой ответ.")

        try:
            llm_payload = json.loads(model_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Локальная LLM не вернула JSON с полями sql/explanation.") from exc

        sql = str(llm_payload.get("sql", "")).strip()
        explanation = str(llm_payload.get("explanation", "")).strip() or "SQL сгенерирован локальной LLM."
        if not sql:
            raise RuntimeError("Локальная LLM вернула пустой SQL.")

        return TranslationResult(sql=sql, explanation=explanation, mode="local-llm")

