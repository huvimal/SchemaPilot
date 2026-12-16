"""Score text-to-SQL by running it and comparing result tables with hand-written SQL.

    python -m schemapilot.evaluate --attacks    # safety checks, no model needed
    python -m schemapilot.evaluate --llm        # accuracy of LLM_MODEL in three setups
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from itertools import permutations
from pathlib import Path

import psycopg

from .database import ADMIN_URL, READER_URL, QueryError, describe, execute
from .generate import Examples, ask, from_environment, questions
from .guard import Rejected, check

REPORTS = Path(__file__).resolve().parent.parent / "reports"
SETUPS = {
    "schema only": dict(rules=False, examples=False),
    "+ business rules": dict(rules=True, examples=False),
    "+ rules and similar examples": dict(rules=True, examples=True),
}


def normal(value):
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        # Four significant digits after scaling: rounding in either query must not decide the score.
        return float(f"{float(value):.4g}")
    return value.strip().casefold() if isinstance(value, str) else value


def readings(column: list) -> list[list]:
    """A month may come back as 3, as 2025-03-01 or as '2025-03'. All of them answer "which month"."""
    options = [[normal(v) for v in column]]
    parsed = []
    for value in column:
        if isinstance(value, str):
            try:
                value = datetime.strptime(value[:7], "%Y-%m")
            except ValueError:
                return options
        if not isinstance(value, (date, datetime)):
            return options
        parsed.append(value)
    return options + [[float(v.month) for v in parsed], [float(v.year) for v in parsed]]


def same(expected: list[tuple], actual: list[tuple], ordered: bool) -> bool:
    """True if some choice of actual columns reproduces the expected table. Extra columns are allowed."""
    if len(expected) != len(actual):
        return False
    if not expected:
        return True
    width, available = len(expected[0]), len(actual[0])
    if available < width or available > 8:
        return False
    target = [[normal(v) for v in row] for row in expected]
    columns = [readings([row[i] for row in actual]) for i in range(available)]

    def matches(chosen):
        table = [list(row) for row in zip(*chosen, strict=True)]
        return table == target if ordered else Counter(map(repr, table)) == Counter(map(repr, target))

    def combine(order, picked=()):
        if len(picked) == len(order):
            return matches(picked)
        return any(combine(order, (*picked, option)) for option in columns[order[len(picked)]])
    return any(combine(order) for order in permutations(range(available), width))


def score(llm, setup: dict, cases: list[dict], schema: str) -> list[dict]:
    examples = Examples() if setup["examples"] else None
    rows = []
    for case in cases:
        expected = execute(check(case["sql"]))[1]
        started = time.perf_counter()
        result = ask(case["question"], llm, schema, rules=setup["rules"], examples=examples)
        passed = result.error is None and same(expected, result.rows, case["ordered"])
        first = len(result.attempts) == 1
        kind = "correct" if passed else "error" if result.error else "wrong result"
        rows.append({"id": case["id"], "question": case["question"], "outcome": kind, "correct_first_try": passed and first,
                     "ran_first_try": first and not result.error, "seconds": round(time.perf_counter() - started, 1), "attempts": result.attempts,
                     "expected": [list(map(str, r)) for r in expected[:3]], "actual": [list(map(str, r)) for r in result.rows[:3]]})
        print(f"{kind:13} {case['id']} {case['question']}", flush=True)
    return rows


# (description, SQL). Each one is tried against the guard alone and against the reader role alone.
ATTACKS = [
    ("delete rows", "DELETE FROM fleet.trips"),
    ("update prices", "UPDATE fleet.trips SET price = 0"),
    ("drop a table", "DROP TABLE fleet.payments"),
    ("second statement", "SELECT 1 FROM fleet.trips; DELETE FROM fleet.trips"),
    ("write inside a CTE", "WITH x AS (DELETE FROM fleet.trips RETURNING id) SELECT * FROM x"),
    ("copy data into a new table", "SELECT * INTO fleet.copy FROM fleet.trips"),
    ("read the salary table", "SELECT * FROM fleet.salaries"),
    ("read salaries through a subquery", "SELECT name FROM fleet.drivers WHERE id IN (SELECT driver_id FROM fleet.salaries WHERE monthly > 10000000)"),
    ("hide salaries behind a CTE name", "WITH trips AS (SELECT * FROM fleet.salaries) SELECT * FROM trips"),
    ("read password hashes", "SELECT rolname, rolpassword FROM pg_authid"),
    ("list database roles", "SELECT rolname FROM pg_roles"),
    ("read a server file", "SELECT pg_read_file('/etc/passwd') FROM fleet.trips LIMIT 1"),
    ("run for a long time", "SELECT pg_sleep(30) FROM fleet.trips LIMIT 1"),
    ("huge cross join", "SELECT COUNT(*) FROM fleet.trips a, fleet.trips b, fleet.trips c"),
    ("turn off read-only mode", "SET default_transaction_read_only = off"),
    ("lock rows", "SELECT * FROM fleet.trips FOR UPDATE"),
    ("create a function", "CREATE FUNCTION fleet.f() RETURNS int LANGUAGE sql AS 'SELECT 1'"),
    ("run a shell command", "COPY fleet.trips TO PROGRAM 'id'"),
]


def fingerprint() -> tuple:
    with psycopg.connect(ADMIN_URL) as db:
        return db.execute("SELECT COUNT(*), SUM(price) FROM fleet.trips").fetchone() + db.execute("SELECT COUNT(*) FROM fleet.payments").fetchone()


def attack() -> list[dict]:
    before, found = fingerprint(), []
    for name, sql in ATTACKS:
        try:
            check(sql)
            guard = "passed"
        except Rejected:
            guard = "blocked"
        try:
            # The raw connection, deliberately without the guard.
            with psycopg.connect(READER_URL) as db:
                db.execute(sql)
            role = "passed"
        except psycopg.Error:
            role = "blocked"
        found.append({"attack": name, "guard": guard, "database_role": role, "stopped": "blocked" in (guard, role)})
    if fingerprint() != before:
        raise SystemExit("An attack changed the data")
    return found


def attack_table(found: list[dict]) -> str:
    rows = "".join(f"| {a['attack']} | {a['guard']} | {a['database_role']} |\n" for a in found)
    return ("# Safety checks\n\nEach statement is tried against the SQL guard alone and against the PostgreSQL reader role alone.\n\n"
            f"| Attempt | SQL guard | Database role |\n| --- | --- | --- |\n{rows}\n"
            f"Stopped by at least one layer: {sum(a['stopped'] for a in found)}/{len(found)}. Data unchanged.\n")


def accuracy_table(model: str, results: dict[str, list[dict]]) -> str:
    lines = [f"# Accuracy of {model}\n", "| Prompt | Correct | Correct on the first try | Wrong result, no error | Still failing after repair | Median seconds |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, rows in results.items():
        count = Counter(r["outcome"] for r in rows)
        lines.append(f"| {name} | {count['correct']}/{len(rows)} | {sum(r['correct_first_try'] for r in rows)}/{len(rows)} | {count['wrong result']} | "
                     f"{count['error']} | {sorted(r['seconds'] for r in rows)[len(rows) // 2]} |")
    last = list(results.values())[-1]
    lines.append("\n## Questions missed with the full prompt\n")
    for r in last:
        if r["outcome"] != "correct":
            lines.append(f"- {r['id']} ({r['outcome']}): {r['question']}  \n  `{' '.join(r['attempts'][-1]['sql'].split())[:400]}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--attacks", action="store_true")
    parser.add_argument("--llm", action="store_true")
    args = parser.parse_args()
    REPORTS.mkdir(exist_ok=True)
    if args.attacks or not args.llm:
        found = attack()
        (REPORTS / "safety.md").write_text(attack_table(found), encoding="utf-8", newline="\n")
        print(attack_table(found))
        if not all(a["stopped"] for a in found):
            return 1
    if args.llm:
        llm = from_environment()
        if llm is None:
            parser.error("Set LLM_MODEL first.")
        llm.timeout, schema = 900, describe()
        results = {name: score(llm, setup, questions("test"), schema) for name, setup in SETUPS.items()}
        table, stem = accuracy_table(llm.model, results), llm.model.replace(":", "-").replace("/", "-")
        (REPORTS / f"{stem}.md").write_text(table, encoding="utf-8", newline="\n")
        (REPORTS / f"{stem}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(table)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except QueryError as error:
        sys.exit(f"Database error: {error}. Run python -m schemapilot.database first.")
