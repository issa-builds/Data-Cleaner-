import csv
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from cleaner.pipeline import clean_dataframe
from make_messy_pdf import HEADERS, printable_rows, write_sample_pdf
from pdf_to_csv import NoTableFound, NoTextLayer, main, read_pdf_table


def borderless_pdf(path):
    """The same table with no grid lines, only spacing, the way many reports are laid out."""
    c = canvas.Canvas(str(path), pagesize=A4)
    xs = [40, 135, 270, 350, 410, 490]
    c.setFont("Helvetica-Bold", 8)
    for x, h in zip(xs, HEADERS):
        c.drawString(x, 780, h)
    c.setFont("Helvetica", 8)
    y = 764
    for row in printable_rows():
        for x, value in zip(xs, row):
            c.drawString(x, y, value)
        y -= 14
    c.drawString(xs[0], y - 6, f"Total customers listed: {len(printable_rows())}")
    c.save()


class PdfExtractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.pdf = write_sample_pdf(cls.tmp / "sample.pdf")
        cls.header, cls.rows, cls.stats = read_pdf_table(cls.pdf)

    def test_header_and_row_counts(self):
        self.assertEqual(self.header, HEADERS)  # "Total Spend\n(KES)" is rejoined
        self.assertEqual(len(self.rows), 29)
        self.assertEqual(self.stats["pages"], 2)
        self.assertEqual(self.stats["repeated_headers"], 1)

    def test_text_outside_the_grid_never_becomes_a_row(self):
        self.assertFalse(any("Total" in r[0] or "Amounts" in r[0] for r in self.rows))

    def test_wrapped_cells_are_repaired(self):
        names = [r[0] for r in self.rows]
        self.assertIn("GRACE WANJIKU", names)               # was "GRACE\nWANJIKU"
        emails = [r[1] for r in self.rows]
        self.assertIn("Grace.Wanjiku@gmail.com", emails)    # was split mid-address
        self.assertIn("sharon.achieng@gmail.com", emails)
        self.assertFalse(any(" " in e or "\n" in e for e in emails))

    def test_every_row_has_the_right_width(self):
        self.assertTrue(all(len(r) == 6 for r in self.rows))
        self.assertEqual(self.stats["ragged"], 0)

    def test_page_selection(self):
        _, rows, stats = read_pdf_table(self.pdf, pages=[2])
        self.assertEqual((len(rows), stats["pages"]), (6, 1))
        with self.assertRaises(ValueError):
            read_pdf_table(self.pdf, pages=[3])

    def test_extracted_pdf_cleans_like_the_excel_original(self):
        raw = pd.DataFrame(self.rows, columns=self.header)
        result = clean_dataframe(raw)
        s = result.stats
        self.assertEqual((s["rows_in"], s["duplicates_merged"], s["rows_out"]), (29, 5, 24))
        self.assertEqual(s["needs_review"], 9)


class FallbackTests(unittest.TestCase):
    def test_table_without_grid_lines(self):
        tmp = Path(tempfile.mkdtemp())
        borderless_pdf(tmp / "plain.pdf")
        header, rows, stats = read_pdf_table(tmp / "plain.pdf")
        self.assertEqual(header, HEADERS)
        self.assertEqual(len(rows), 29)
        self.assertEqual(rows[0][:3], ["Grace Wanjiku", "grace.wanjiku@gmail.com", "0712345678"])
        self.assertEqual(len(stats["skipped"]), 1)  # the totals line is reported, not silently dropped
        self.assertIn("Total customers listed: 29", stats["skipped"][0])

    def test_pdf_with_no_text_is_reported_as_scanned(self):
        tmp = Path(tempfile.mkdtemp())
        c = canvas.Canvas(str(tmp / "scan.pdf"), pagesize=A4)
        c.rect(50, 50, 200, 200, fill=1)   # a page with ink but no text, like a scan
        c.save()
        with self.assertRaises(NoTextLayer):
            read_pdf_table(tmp / "scan.pdf")
        self.assertEqual(main([str(tmp / "scan.pdf")]), 2)

    def test_text_without_a_table(self):
        tmp = Path(tempfile.mkdtemp())
        c = canvas.Canvas(str(tmp / "letter.pdf"), pagesize=A4)
        c.drawString(72, 700, "Dear customer, thank you for your order.")
        c.save()
        with self.assertRaises(NoTableFound):
            read_pdf_table(tmp / "letter.pdf")


class CliTests(unittest.TestCase):
    def test_pdf_to_clean_files_in_one_command(self):
        tmp = Path(tempfile.mkdtemp())
        pdf = write_sample_pdf(tmp / "register.pdf")
        code = main([str(pdf), "--name", "register", "--out", str(tmp / "jobs"), "--clean"])
        self.assertEqual(code, 0)
        job = tmp / "jobs" / "register"
        with open(job / "register_extracted.csv", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(len(rows), 30)  # header + 29
        for name in ("register_clean.xlsx", "register_change_report.xlsx", "register_original.pdf"):
            self.assertTrue((job / name).exists(), name)

    def test_running_twice_makes_a_second_job_instead_of_overwriting(self):
        tmp = Path(tempfile.mkdtemp())
        pdf = write_sample_pdf(tmp / "register.pdf")
        for _ in range(2):
             self.assertEqual(main([str(pdf), "--name", "register", "--out", str(tmp / "jobs"), "--extract-only"]), 0)
        self.assertTrue((tmp / "jobs" / "register" / "register_extracted.csv").exists())
        self.assertTrue((tmp / "jobs" / "register_2" / "register_2_extracted.csv").exists())


if __name__ == "__main__":
    unittest.main()