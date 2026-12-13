import unittest
from decimal import Decimal

from app.ingest import parse

HEADER = "meter_id,timestamp,consumption_kwh\n"
FIRST = "M01,2026-04-05T00:00:00+07:00,31.910\n"
SECOND = "M01,2026-04-05T00:30:00+07:00,35.000\n"


class Intervals(unittest.TestCase):
    def test_duplicate_in_different_zone(self):
        same = "M01,2026-04-04T17:00:00+00:00,31.910\n"
        with self.assertRaisesRegex(ValueError, "Строка 3: повтор интервала M01, 2026-04-04T17:00"):
            parse("day.csv", (HEADER + FIRST + same).encode(), 30, {})

    def test_missing_second_half(self):
        with self.assertRaisesRegex(ValueError, "M01: отсутствует интервал 2026-04-04T17:30"):
            parse("day.csv", (HEADER + FIRST).encode(), 30, {})

    def test_missing_first_half(self):
        with self.assertRaisesRegex(ValueError, "M01: отсутствует интервал 2026-04-04T17:00"):
            parse("day.csv", (HEADER + SECOND).encode(), 30, {})

    def test_complete_reversed_pair(self):
        values, count = parse("day.csv", (HEADER + SECOND + FIRST).encode(), 30, {})
        self.assertEqual((list(values.values()), count), ([Decimal("66.910")], 1))
