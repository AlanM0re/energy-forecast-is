import unittest

from app.ingest import parse


class CsvErrors(unittest.TestCase):
    def test_unclosed_quote(self):
        data = b'meter_id,timestamp,consumption_kwh\nM01,2026-04-05T00:00:00+07:00,"66.910'
        with self.assertRaisesRegex(ValueError, "Строка 2.*кавычки"):
            parse("day.csv", data, 60, {})

    def test_unclosed_quote_with_semicolon(self):
        data = b'meter_id;timestamp;consumption_kwh\nM01;2026-04-05T00:00:00+07:00;"66.910'
        with self.assertRaisesRegex(ValueError, "Строка 2.*кавычки"):
            parse("day.csv", data, 60, {})
