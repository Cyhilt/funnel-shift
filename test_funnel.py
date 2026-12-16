import unittest
from analyze import simulate, aggregate, decompose


def event(i, action, ts, period='A', device='mobile'):
    return i, 'u', period, device, action, ts


class FunnelTests(unittest.TestCase):
    def setUp(self):
        self.events = [event(1,'view',0),event(2,'cart',2),event(3,'pay',1800)]

    def test_decomposition(self):
        rows, duplicates = aggregate(simulate())
        self.assertEqual(duplicates, 100)
        self.assertEqual(decompose(rows), dict(a=44,b=31,within=5,mix=-18,total=-13,fixed=49))

    def test_unordered_and_boundary(self):
        rows, _ = aggregate(self.events[::-1])
        self.assertEqual(rows[0]['payers'], 1)
        rows, _ = aggregate(self.events, window=1799)
        self.assertEqual(rows[0]['payers'], 0)

    def test_before_and_same_second(self):
        for ts in (1,2):
            rows, _ = aggregate(self.events[:2]+[event(4,'pay',ts)])
            self.assertEqual(rows[0]['payers'], 0)

    def test_period_isolation(self):
        rows, _ = aggregate(self.events[:2]+[event(4,'pay',10,'B')])
        self.assertEqual(rows[0]['payers'], 0)

    def test_conflict(self):
        with self.assertRaises(ValueError):
            aggregate(self.events+[event(3,'pay',30)])

    def test_incomplete_coverage(self):
        with self.assertRaises(ValueError):
            decompose(aggregate(self.events)[0])

    def test_first_device_and_one_payment(self):
        rows, _ = aggregate(self.events+[event(4,'view',1,device='desktop'),event(5,'pay',20)])
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['device'],rows[0]['payers']), ('mobile',1))
