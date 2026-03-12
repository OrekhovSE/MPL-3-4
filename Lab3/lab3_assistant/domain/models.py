from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd


@dataclass(frozen=True)
class TranslationResult:
    sql: str
    explanation: str
    mode: str


@dataclass(frozen=True)
class QuerySuccessResult:
    question: str
    mode: str
    explanation: str
    sql: str
    safe_sql: str
    df: pd.DataFrame
    attempts: int
    status: Literal["success"] = "success"


@dataclass(frozen=True)
class QueryErrorResult:
    question: str
    message: str
    status: Literal["error"] = "error"


QueryResult = QuerySuccessResult | QueryErrorResult
