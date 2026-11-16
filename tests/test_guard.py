import unittest
from guard import validate
from catalog import PLANS,compile_plan


class GuardTests(unittest.TestCase):
    def test_all_curated_queries_parse(self):
        for plan in PLANS:
            for year in (None,2024,2025):
                self.assertTrue(validate(compile_plan(plan,year)).startswith('SELECT'))

    def test_rejects_mutations_and_multiple_statements(self):
        for q in ['DELETE FROM sales.orders','SELECT id FROM sales.orders; DROP TABLE sales.orders',
            'SELECT * INTO sales.copy FROM sales.orders','SELECT * FROM sales.orders FOR UPDATE']:
            with self.subTest(q=q),self.assertRaises(ValueError):validate(q)

    def test_rejects_catalog_private_and_foreign_tables(self):
        for q in ['SELECT * FROM pg_catalog.pg_authid','SELECT * FROM sales.private_notes','SELECT * FROM public.orders','SELECT * FROM orders']:
            with self.subTest(q=q),self.assertRaises(ValueError):validate(q)

    def test_rejects_side_effect_and_expensive_functions(self):
        for q in ["SELECT set_config('statement_timeout','0',true) FROM sales.orders",'SELECT pg_sleep(10) FROM sales.orders',
            "SELECT pg_read_file('postgresql.conf') FROM sales.orders",'SELECT generate_series(1,1000000) FROM sales.orders']:
            with self.subTest(q=q),self.assertRaises(ValueError):validate(q)

    def test_rejects_hidden_nested_queries(self):
        for q in ['WITH x AS (DELETE FROM sales.orders RETURNING *) SELECT * FROM x',
            'SELECT * FROM (SELECT * FROM sales.orders) q','SELECT id FROM sales.orders UNION SELECT id FROM sales.customers']:
            with self.subTest(q=q),self.assertRaises(ValueError):validate(q)

    def test_invalid_year_is_not_interpolated(self):
        for y in [2023,2030,"2025; DROP TABLE sales.orders"]:
            with self.assertRaises(ValueError):compile_plan('revenue',y)
