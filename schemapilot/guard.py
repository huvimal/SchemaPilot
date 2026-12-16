"""Check generated SQL by its syntax tree before it reaches PostgreSQL.

The database role is the real boundary. This layer exists to give clear errors, stop expensive
or odd queries early, and cover functions a read-only role may still call.
"""
from __future__ import annotations

import sqlglot
from sqlglot import exp

from .database import SCHEMA, TABLES

FUNCTIONS = {
    "ABS", "AND", "OR", "AVG", "CASE", "CAST", "CEIL", "COALESCE", "CONCAT", "COUNT", "CURRENT_DATE", "CURRENT_TIMESTAMP", "DATE", "DATE_PART",
    "DATE_TRUNC", "DENSE_RANK", "EXTRACT", "FLOOR", "GREATEST", "IF", "LEAST", "LENGTH", "LOWER", "MAX", "MIN", "NULLIF", "RANK", "ROUND", "ROW_NUMBER",
    "SUM", "TIMESTAMP_TRUNC", "TO_CHAR", "TIME_TO_STR", "TRIM", "UPPER", "YEAR", "MONTH", "LAG", "LEAD", "STRING_AGG", "GROUP_CONCAT", "EXISTS", "MAKE_DATE", "DATE_FROM_PARTS",
    "PERCENTILE_CONT", "FILTER", "INTERVAL", "AGE", "CURRENT_TIME", "TS_OR_DS_TO_DATE", "ARRAY_AGG", "UNNEST", "POWER", "POW",
}
FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.TruncateTable, exp.Command, exp.Into, exp.Lock, exp.Copy, exp.Set)
MAX_ROWS = 200


class Rejected(ValueError):
    """The SQL is not allowed. The message is written to help a model fix it."""


def check(text: str) -> str:
    """Return one safe, normalized SELECT with a row limit, or raise Rejected."""
    if not text.strip() or len(text) > 4000:
        raise Rejected("Cần đúng một câu SELECT, tối đa 4000 ký tự")
    try:
        trees = [t for t in sqlglot.parse(text, read="postgres") if t is not None]
    except sqlglot.errors.SqlglotError as error:
        raise Rejected(f"Sai cú pháp: {str(error).splitlines()[0][:150]}") from None
    if len(trees) != 1 or not isinstance(trees[0], exp.Query):
        raise Rejected("Chỉ được dùng đúng một câu SELECT")
    tree = trees[0]
    if found := next((n for n in tree.walk() if isinstance(n, FORBIDDEN)), None):
        raise Rejected(f"Không được dùng {found.key.upper()}")
    local = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    tables = list(tree.find_all(exp.Table))
    if not tables:
        raise Rejected("Câu truy vấn phải đọc từ bảng trong schema fleet")
    for table in tables:
        if not table.db and table.name.lower() in local:
            continue
        if table.catalog or table.db.lower() not in ("", SCHEMA) or table.name.lower() not in TABLES:
            raise Rejected(f"Không được đọc bảng {table.sql(dialect='postgres')}. Các bảng hợp lệ: {', '.join(TABLES)}")
        # Models often forget the schema name; the meaning is unambiguous, so add it.
        table.set("db", exp.to_identifier(SCHEMA))
    for function in tree.find_all(exp.Func):
        name = (function.name if isinstance(function, exp.Anonymous) else function.sql_name()).upper()
        if name not in FUNCTIONS:
            raise Rejected(f"Hàm {name} không nằm trong danh sách cho phép")
    limit = tree.args.get("limit")
    value = limit.expression if isinstance(limit, exp.Limit) else None
    if limit is None or not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= MAX_ROWS):
        tree = tree.limit(MAX_ROWS)
    return tree.sql(dialect="postgres")
