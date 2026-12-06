from django.test import SimpleTestCase

from .plates import normalize_iranian_plate


class IranPlateFormatTests(SimpleTestCase):
    def test_normalizes_persian_arabic_and_latin_digits(self):
        self.assertEqual(normalize_iranian_plate("۱۲ ب ۳۴۵ ایران ۶۷"), "12ب34567")
        self.assertEqual(normalize_iranian_plate("١٢ ي 345–٦٧"), "12ی34567")
        self.assertEqual(normalize_iranian_plate("۰۸ الف ۱۰۵-۰۲"), "08الف10502")

    def test_rejects_incomplete_or_ambiguous_readings(self):
        for value in ("12ب345", "12O34567", "1234567", "پارکینگ 12ب34567", "12ب345678"):
            with self.subTest(value=value):
                self.assertIsNone(normalize_iranian_plate(value))
