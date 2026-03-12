from __future__ import annotations


ALLOWED_SCHEMA: dict[str, set[str]] = {
    "sales": {"sale_date", "product", "region", "revenue", "qty"},
}

