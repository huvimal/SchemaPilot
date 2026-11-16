import unittest
from database import fixture
from evaluate import expected


class ReferenceTests(unittest.TestCase):
    def test_fixture_keys_and_coverage(self):
        cs,ps,orders,items=fixture()
        self.assertEqual((len(cs),len(ps),len(orders),len(items)),(20,10,120,240))
        self.assertEqual(len({(x[0],x[1]) for x in items}),len(items))
        self.assertEqual({o[2].year for o in orders},{2024,2025})

    def test_independent_reference_status_counts(self):
        self.assertEqual(expected('status',2025),[{'status':'cancelled','order_count':10},{'status':'paid','order_count':30},
            {'status':'pending','order_count':10},{'status':'refunded','order_count':10}])

    def test_revenue_partitions_match(self):
        from decimal import Decimal
        total=Decimal(expected('revenue',2025)[0]['revenue'])
        self.assertEqual(total,sum(Decimal(r['revenue']) for r in expected('monthly',2025)))
        self.assertEqual(total,sum(Decimal(r['revenue']) for r in expected('region',2025)))
