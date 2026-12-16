"""Needs the database from docker compose, prepared with python -m schemapilot.database."""
import io
import json
import unittest
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from schemapilot.database import QueryError, describe, execute
from schemapilot.evaluate import attack, same
from schemapilot.generate import LLM, Examples, ModelError, ask, extract_sql, questions
from schemapilot.guard import MAX_ROWS, Rejected, check


class GuardTests(unittest.TestCase):
    def test_adds_schema_and_limit(self):
        sql = check("SELECT name FROM customers")
        self.assertIn("fleet.customers", sql)
        self.assertIn(f"LIMIT {MAX_ROWS}", sql)

    def test_replaces_a_large_limit_and_keeps_a_small_one(self):
        self.assertIn(f"LIMIT {MAX_ROWS}", check("SELECT id FROM fleet.trips LIMIT 100000"))
        self.assertTrue(check("SELECT id FROM fleet.trips LIMIT 3").endswith("LIMIT 3"))

    def test_allows_cte_subquery_and_window(self):
        check("WITH x AS (SELECT trip_id, SUM(amount) AS a FROM fleet.payments GROUP BY 1) SELECT AVG(a) FROM x")
        check("SELECT id, RANK() OVER (ORDER BY price DESC) FROM fleet.trips WHERE price > (SELECT AVG(price) FROM fleet.trips)")

    def test_rejects_other_tables_and_functions(self):
        for sql in ("SELECT * FROM fleet.salaries", "SELECT * FROM pg_roles", "SELECT pg_sleep(1) FROM fleet.trips", "SELECT 1", "",
                    "SELECT id FROM fleet.trips; SELECT 2", "SELECT * FROM other.trips"):
            with self.subTest(sql), self.assertRaises(Rejected):
                check(sql)


class CompareTests(unittest.TestCase):
    def test_order_matters_only_when_asked(self):
        self.assertTrue(same([("a", 1), ("b", 2)], [("b", 2), ("a", 1)], ordered=False))
        self.assertFalse(same([("a", 1), ("b", 2)], [("b", 2), ("a", 1)], ordered=True))

    def test_extra_and_swapped_columns_are_accepted(self):
        self.assertTrue(same([("a", Decimal("5.00"))], [(5.0, "x", "A")], ordered=False))

    def test_wrong_value_and_missing_row_fail(self):
        self.assertFalse(same([("a", 100)], [("a", 101)], ordered=False))
        self.assertFalse(same([("a", 1), ("a", 1)], [("a", 1)], ordered=False))

    def test_values_must_stay_in_the_same_row(self):
        self.assertFalse(same([("a", 1), ("b", 2)], [("a", 2), ("b", 1)], ordered=False))

    def test_month_can_be_a_date(self):
        self.assertTrue(same([(3, 10)], [(datetime(2025, 3, 1), 10)], ordered=True))
        self.assertTrue(same([(3, 10)], [("2025-03", 10)], ordered=True))


class GenerateTests(unittest.TestCase):
    def test_extracts_sql(self):
        self.assertEqual(extract_sql("Đây:\n```sql\nSELECT 1\n```"), "SELECT 1")
        self.assertEqual(extract_sql("Kết quả: SELECT 2"), "SELECT 2")

    def test_database_error_is_sent_back_and_repaired(self):
        replies = iter(["SELECT revenue FROM fleet.trips", "```sql\nSELECT COUNT(*) FROM fleet.customers\n```"])
        seen = []

        def llm(messages):
            seen.append(messages[-1]["content"])
            return next(replies)
        result = ask("Có bao nhiêu khách?", llm, "")
        self.assertIsNone(result.error)
        self.assertEqual((result.rows, len(result.attempts)), ([(15,)], 2))
        self.assertIn("revenue", seen[1])

    def test_gives_up_after_the_repair_budget(self):
        result = ask("x", lambda m: "DROP TABLE fleet.trips", "", repairs=2)
        self.assertEqual(len(result.attempts), 3)
        self.assertIn("SELECT", result.error)

    def test_examples_never_include_test_questions(self):
        test = {q["question"] for q in questions("test")}
        for question in test:
            self.assertFalse({e["question"] for _, e in Examples().nearest(question)} & test)

    def test_model_errors_do_not_leak_the_key(self):
        with self.assertRaises(ModelError) as caught:
            LLM("m", "http://x", "SECRET", opener=lambda *a, **k: io.BytesIO(b"oops"))([])
        self.assertNotIn("SECRET", str(caught.exception))


class DatabaseTests(unittest.TestCase):
    def test_schema_text_hides_the_salary_table(self):
        text = describe()
        self.assertIn("fleet.trips", text)
        self.assertNotIn("salaries", text)

    def test_every_reference_query_passes_the_guard_and_returns_rows(self):
        for question in questions():
            with self.subTest(question["id"]):
                self.assertTrue(execute(check(question["sql"]))[1])

    def test_slow_query_is_stopped(self):
        with self.assertRaisesRegex(QueryError, "thời gian"):
            execute("SELECT COUNT(*) FROM fleet.trips a, fleet.trips b, fleet.trips c")

    def test_every_attack_is_stopped(self):
        self.assertTrue(all(a["stopped"] for a in attack()))


class ApiTests(unittest.TestCase):
    def test_without_a_model(self):
        with patch.dict("os.environ", {"LLM_MODEL": ""}), TestClient(api.app) as client:
            solved = questions("dev")[0]["question"]
            body = client.post("/ask", json={"question": solved}).json()
            self.assertEqual(body["mode"], "solved_question")
            self.assertTrue(body["sql"].startswith("SELECT"))
            self.assertEqual(client.post("/ask", json={"question": "Thời tiết hôm nay ra sao?"}).json()["mode"], "no_match")
            self.assertEqual(client.post("/ask", json={"question": " "}).status_code, 422)
            json.dumps(body)


if __name__ == "__main__":
    unittest.main()
