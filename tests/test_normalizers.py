import unittest
from datetime import date, datetime

from cleaner.normalizers import (normalize_city, normalize_email, normalize_name, normalize_phone,
                                 parse_amount, parse_date)


class PhoneTests(unittest.TestCase):
    def test_all_common_shapes_land_on_the_same_number(self):
        for raw in ("0712345678", "712345678", "+254712345678", "254712345678", "0712 345 678",
                    "0712-345-678", "(0712) 345678", "00254712345678", 712345678, 712345678.0,
                    "2540712345678"):
            self.assertEqual(normalize_phone(raw), ("+254712345678", None), raw)

    def test_01_range(self):
        self.assertEqual(normalize_phone("0110789012")[0], "+254110789012")
        self.assertEqual(normalize_phone("110789012")[0], "+254110789012")

    def test_bad_numbers_are_flagged_not_guessed(self):
        for raw in ("07123", "N/A", "0812345678", "123456789012"):
            value, problem = normalize_phone(raw)
            self.assertIsNone(value, raw)
            self.assertTrue(problem, raw)

    def test_blank_is_not_a_problem(self):
        self.assertEqual(normalize_phone(""), (None, None))
        self.assertEqual(normalize_phone(None), (None, None))


class DateTests(unittest.TestCase):
    def test_formats(self):
        cases = {"2024-03-05": date(2024, 3, 5), "18/03/2024": date(2024, 3, 18), "21-Apr-24": date(2024, 4, 21),
                 "May 9, 2024": date(2024, 5, 9), "5 March 2024": date(2024, 3, 5), "31.08.2024": date(2024, 8, 31)}
        for raw, expected in cases.items():
            self.assertEqual(parse_date(raw)[0], expected, raw)

    def test_excel_serial_and_datetime(self):
        self.assertEqual(parse_date(45439), (date(2024, 5, 27), "serial"))
        self.assertEqual(parse_date(datetime(2024, 4, 2, 0, 0))[0], date(2024, 4, 2))

    def test_ambiguity_follows_the_chosen_policy(self):
        self.assertEqual(parse_date("03/04/2024"), (date(2024, 4, 3), "ambiguous"))
        self.assertEqual(parse_date("03/04/2024", dayfirst=False), (date(2024, 3, 4), "ambiguous"))
        self.assertEqual(parse_date("05/05/2024"), (date(2024, 5, 5), None))  # same either way

    def test_impossible_order_is_swapped_and_noted(self):
        self.assertEqual(parse_date("09/15/2024"), (date(2024, 9, 15), "swapped"))

    def test_garbage(self):
        self.assertIsNone(parse_date("soon")[0])
        self.assertIsNone(parse_date("31/02/2024")[0])


class OtherFieldTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(normalize_name("  john   KAMAU "), "John Kamau")
        self.assertEqual(normalize_name("njeri, mary"), "Mary Njeri")
        self.assertEqual(normalize_name("sharon achieng"), "Sharon Achieng")
        self.assertEqual(normalize_name("o'brien"), "O'Brien")
        self.assertEqual(normalize_name("Patrick O'Neill"), "Patrick O'Neill")
        self.assertEqual(normalize_name("Ruth McKenzie"), "Ruth McKenzie")  # mixed case is left alone

    def test_email(self):
        self.assertEqual(normalize_email(" JKamau@Yahoo.com "), ("jkamau@yahoo.com", None))
        self.assertEqual(normalize_email("lucy@gmail")[0], None)

    def test_city(self):
        for raw in ("nairobi", "NBI", " Nairobi ", "NRB"):
            self.assertEqual(normalize_city(raw), ("Nairobi", None))
        self.assertEqual(normalize_city("thika")[0], "Thika")
        self.assertTrue(normalize_city("thika")[1])

    def test_amount(self):
        for raw, expected in (("KES 12,500", 12500.0), ("Ksh. 15,200", 15200.0), ("22000.00", 22000.0),
                              (4100, 4100.0), ("6,400", 6400.0)):
            self.assertEqual(parse_amount(raw)[0], expected, raw)
        self.assertEqual(parse_amount("TBC")[0], None)


if __name__ == "__main__":
    unittest.main()