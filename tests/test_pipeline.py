import unittest

import pandas as pd

from cleaner.pipeline import clean_dataframe
from make_messy_data import build_rows

HEADERS = ["Customer Name", "Email", "Phone", "City", "Signup Date", "Total Spend (KES)"]


def run(dayfirst=True):
    return clean_dataframe(pd.DataFrame(build_rows(), columns=HEADERS), dayfirst=dayfirst)


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run()
        cls.clean = cls.result.clean

    def test_row_counts(self):
        s = self.result.stats
        self.assertEqual((s["rows_in"], s["blank_rows"], s["duplicates_merged"], s["rows_out"]), (30, 1, 5, 24))

    def test_every_phone_is_normalised_or_blank(self):
        for phone in self.clean["Phone"].dropna():
            self.assertRegex(phone, r"^\+254[17]\d{8}$")

    def test_emails_are_lowercase(self):
        for email in self.clean["Email"].dropna():
            self.assertEqual(email, email.lower())

    def test_duplicates_merge_and_fill_gaps(self):
        grace = self.clean[self.clean["Name"] == "Grace Wanjiku"]
        self.assertEqual(len(grace), 1)
        self.assertEqual(grace.iloc[0]["Total Spend (KES)"], 12500.0)
        self.assertEqual(len(self.clean[self.clean["Name"] == "Esther Akinyi"]), 1)

    def test_phone_plus_name_merges_and_records_the_email_conflict(self):
        mary = [d for d in self.result.duplicates if d["removed_row"] == 27][0]
        self.assertEqual(mary["kept_row"], 4)
        self.assertEqual(mary["matched_on"], "phone + name")
        self.assertIn("mary.n@gmail.com", mary["conflicts"])

    def test_shared_phone_with_different_names_is_not_merged(self):
        self.assertEqual(len(self.clean[self.clean["Name"].isin(["Peter Otieno", "Wilson Otieno"])]), 2)
        self.assertTrue(any("Not merged" in r["issue"] for r in self.result.review))

    def test_review_list_catches_the_known_problems(self):
        issues = " | ".join(r["issue"] for r in self.result.review)
        for expected in ("Invalid email", "Not a valid Kenyan mobile", "Ambiguous date", "swapped", "City is not in the known list"):
            self.assertIn(expected, issues)
        self.assertEqual(len(self.result.review), 9)

    def test_invalid_values_are_cleared_but_still_reported(self):
        self.assertEqual(self.clean["Phone"].isna().sum(), 2)
        cleared = [c for c in self.result.changes if c["rule"] == "Invalid value cleared"]
        self.assertTrue(any(c["before"] == "N/A" for c in cleared))

    def test_dates_are_real_dates(self):
        self.assertEqual(self.clean["Signup Date"].dropna().map(type).nunique(), 1)

    def test_monthfirst_changes_ambiguous_dates_only(self):
        other = run(dayfirst=False).clean
        faith_a = self.clean[self.clean["Name"] == "Faith Chebet"].iloc[0]["Signup Date"]
        faith_b = other[other["Name"] == "Faith Chebet"].iloc[0]["Signup Date"]
        self.assertNotEqual(faith_a, faith_b)

    def test_unrecognisable_sheet_raises(self):
        with self.assertRaises(ValueError):
            clean_dataframe(pd.DataFrame({"foo": [1], "bar": [2]}))


if __name__ == "__main__":
    unittest.main()