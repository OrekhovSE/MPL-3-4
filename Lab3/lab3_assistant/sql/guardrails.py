from __future__ import annotations

from dataclasses import dataclass
import re

from sqlglot import (
    exp,
    parse_one,
)
from sqlglot.errors import ParseError


class GuardrailError(ValueError):
    """Ошибка проверки безопасности SQL."""


@dataclass(frozen=True)
class GuardrailResult:
    sql: str
    added_limit: bool


FORBIDDEN_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "GRANT",
    "REVOKE",
}

SQL_KEYWORDS = {
    "SELECT",
    "FROM",
    "JOIN",
    "LEFT",
    "RIGHT",
    "INNER",
    "OUTER",
    "ON",
    "WHERE",
    "GROUP",
    "BY",
    "ORDER",
    "ASC",
    "DESC",
    "LIMIT",
    "AND",
    "OR",
    "NOT",
    "AS",
    "SUM",
    "AVG",
    "MIN",
    "MAX",
    "COUNT",
    "DISTINCT",
    "TRUE",
    "FALSE",
    "NULL",
    "DATE",
}


def _normalize_schema(allowed_schema: dict[str, set[str]]) -> dict[str, set[str]]:
    return {
        table.lower(): {column.lower() for column in columns}
        for table, columns in allowed_schema.items()
    }


def validate_and_secure_sql(
    sql: str,
    allowed_schema: dict[str, set[str]],
    default_limit: int = 100,
    max_limit: int = 500,
) -> GuardrailResult:
    candidate = (sql or "").strip()
    if not candidate:
        raise GuardrailError("SQL-запрос пуст.")

    if ";" in candidate:
        if candidate.count(";") > 1 or not candidate.endswith(";"):
            raise GuardrailError("Нельзя выполнять несколько SQL-выражений.")
        candidate = candidate[:-1].strip()

    upper = candidate.upper()
    if not upper.startswith("SELECT"):
        raise GuardrailError("Разрешены только SELECT-запросы.")

    for keyword in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{keyword}\b", upper):
            if keyword != "DELETE":
                raise GuardrailError(f"Ключевое слово '{keyword}' запрещено.")
            raise GuardrailError("DELETE запрещен.")

    parsed_query = _parse_sql(candidate)
    normalized_schema = _normalize_schema(allowed_schema)

    _validate_tables(parsed_query, normalized_schema)
    _reject_wildcard_columns(candidate)
    _validate_columns(candidate, normalized_schema, parsed_query)

    secured_sql, added_limit = _enforce_limit(candidate, default_limit=default_limit, max_limit=max_limit)
    return GuardrailResult(sql=secured_sql, added_limit=added_limit)


def _parse_sql(sql: str) -> exp.Expression:
    try:
        return parse_one(sql, read="postgres")
    except ParseError as exc:
        raise GuardrailError(f"Не удалось разобрать SQL: {exc}") from exc


def _validate_tables(parsed_query: exp.Expression, allowed_schema: dict[str, set[str]]) -> None:
    tables = _extract_tables(parsed_query)
    if not tables:
        raise GuardrailError("Запрос должен ссылаться хотя бы на одну таблицу.")

    allowed_tables = set(allowed_schema.keys())
    for table in tables:
        if table not in allowed_tables:
            raise GuardrailError(f"Таблица '{table}' не разрешена.")


def _extract_tables(parsed_query: exp.Expression) -> set[str]:
    cte_aliases = _extract_cte_aliases(parsed_query)
    tables: set[str] = set()
    for table in parsed_query.find_all(exp.Table):
        table_name = (table.name or "").lower()
        if not table_name or table_name in cte_aliases:
            continue
        tables.add(table_name)
    return tables


def _extract_cte_aliases(parsed_query: exp.Expression) -> set[str]:
    aliases: set[str] = set()
    for cte in parsed_query.find_all(exp.CTE):
        alias = (cte.alias or "").lower()
        if alias:
            aliases.add(alias)
    return aliases


def _validate_columns(
    sql: str,
    allowed_schema: dict[str, set[str]],
    parsed_query: exp.Expression,
) -> None:
    sql_no_literals = _strip_string_literals(sql)
    alias_mapping = _extract_alias_mapping(parsed_query)
    derived_aliases = _extract_derived_aliases(sql_no_literals)
    allowed_tables = set(allowed_schema.keys())
    all_columns = set().union(*allowed_schema.values()) if allowed_schema else set()
    allowed_identifiers = set(alias_mapping.keys()) | allowed_tables | all_columns | derived_aliases

    tokens = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", sql_no_literals)
    for token in tokens:
        upper = token.upper()
        if upper in SQL_KEYWORDS:
            continue
        if token.lower() in allowed_identifiers:
            continue

        raise GuardrailError(f"Идентификатор '{token}' не разрешен.")

    dotted_columns = re.findall(
        r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b",
        sql_no_literals,
    )
    for alias_or_table, column in dotted_columns:
        table = alias_mapping.get(alias_or_table.lower(), alias_or_table.lower())
        if table not in allowed_schema:
            raise GuardrailError(f"Алиас/таблица '{alias_or_table}' не разрешены.")
        if column.lower() not in allowed_schema[table]:
            raise GuardrailError(f"Колонка '{column}' не разрешена для таблицы '{table}'.")


def _reject_wildcard_columns(sql: str) -> None:
    match = re.search(r"\bselect\b(.*?)\bfrom\b", sql, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return
    select_part = match.group(1)
    sanitized = re.sub(r"count\s*\(\s*\*\s*\)", "", select_part, flags=re.IGNORECASE)
    if "*" in sanitized:
        raise GuardrailError("Подстановочный символ '*' запрещен в списке SELECT.")


def _extract_alias_mapping(parsed_query: exp.Expression) -> dict[str, str]:
    alias_mapping: dict[str, str] = {}
    cte_aliases = _extract_cte_aliases(parsed_query)

    for table in parsed_query.find_all(exp.Table):
        table_name = (table.name or "").lower()
        if not table_name or table_name in cte_aliases:
            continue

        alias_mapping[table_name] = table_name
        alias = (table.alias or "").lower()
        if alias and alias.upper() not in SQL_KEYWORDS:
            alias_mapping[alias] = table_name

    return alias_mapping


def _extract_derived_aliases(sql: str) -> set[str]:
    aliases = set()
    alias_pattern = re.compile(
        r"\bas\s+([a-zA-Z_][a-zA-Z0-9_]*)\b",
        flags=re.IGNORECASE,
    )
    for match in alias_pattern.finditer(sql):
        alias = match.group(1)
        if alias.upper() not in SQL_KEYWORDS:
            aliases.add(alias.lower())
    return aliases


def _strip_string_literals(sql: str) -> str:
    return re.sub(r"'(?:''|[^'])*'", "''", sql)


def _enforce_limit(sql: str, default_limit: int, max_limit: int) -> tuple[str, bool]:
    limit_pattern = re.compile(r"\blimit\s+(\d+)\b", flags=re.IGNORECASE)
    match = limit_pattern.search(sql)
    if match:
        current = int(match.group(1))
        if current > max_limit:
            secured = limit_pattern.sub(f"LIMIT {max_limit}", sql, count=1)
            return secured, False
        return sql, False

    if re.search(r"\blimit\b", sql, flags=re.IGNORECASE):
        raise GuardrailError("LIMIT должен быть числом.")

    return f"{sql} LIMIT {default_limit}", True

