"""Регрессия чтения измерений до обращения к базе данных."""
import io
import unittest
from decimal import Decimal

from openpyxl import Workbook

from app.ingest import COLUMNS, parse


class ImportFormats(unittest.TestCase):
    def test_first_sheet_even_if_notes_active(self):
        book = Workbook()
        book.active.append(COLUMNS)
        book.active.append(["M01", "2026-04-05T00:00:00+07:00", "66.910"])
        book.create_sheet("Примечания").append(["Текст"])
        book.active = 1
        data = io.BytesIO()
        book.save(data)
        book.close()
        values, expected = parse("day.xlsx", data.getvalue(), 60, {})
        self.assertEqual(expected, 1)
        self.assertEqual(list(values.values()), [Decimal("66.910")])

    def test_semicolon_mapping_and_bom(self):
        text = "точка;дата;расход\r\nM01;2026-04-05T00:00:00+07:00;66.910\r\n"
        mapping = dict(zip(COLUMNS, ["точка", "дата", "расход"]))
        values, count = parse("day.csv", text.encode("utf-8-sig"), 60, mapping)
        self.assertEqual((list(values.values()), count), ([Decimal("66.910")], 1))
