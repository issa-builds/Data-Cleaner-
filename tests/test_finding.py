import tempfile
import unittest
from pathlib import Path
from unittest import mock

import clean
import pdf_to_csv
from cleaner.jobs import ask_for_file, find_file, list_candidates
from make_messy_pdf import write_sample_pdf

CSV_TEXT = "Customer Name,Phone,City\nJane Doe,0712345678,nairobi\nJohn Roe,722111222,msa\n"


def make_root():
    root = Path(tempfile.mkdtemp())
    (root / "data").mkdir()
    (root / "data" / "Clients.csv").write_text(CSV_TEXT)
    write_sample_pdf(root / "data" / "register.pdf")
    (root / "data" / "notes.txt").write_text("not a data file")
    return root


class FindFileTests(unittest.TestCase):
    def test_candidates_are_the_data_files_only(self):
        root = make_root()
        names = [p.name for p in list_candidates(root)]
        self.assertEqual(names, ["Clients.csv", "register.pdf"])

    def test_a_bare_name_is_found_in_the_data_folder(self):
        root = make_root()
        self.assertEqual(find_file("register.pdf", root), root / "data" / "register.pdf")

    def test_names_are_matched_ignoring_case(self):
        root = make_root()
        self.assertEqual(find_file("CLIENTS.CSV", root), root / "data" / "Clients.csv")

    def test_a_list_number_picks_the_file(self):
        root = make_root()
        self.assertEqual(find_file("2", root), root / "data" / "register.pdf")
        self.assertIsNone(find_file("9", root))

    def test_full_paths_still_work_and_unknown_names_return_none(self):
        root = make_root()
        self.assertEqual(find_file(str(root / "data" / "Clients.csv"), root), root / "data" / "Clients.csv")
        self.assertIsNone(find_file("missing.csv", root))

    def test_already_extracted_tables_are_offered(self):
        root = make_root()
        job = root / "output" / "messy-pdf"
        job.mkdir(parents=True)
        (job / "messy-pdf_extracted.csv").write_text(CSV_TEXT)
        self.assertIn("messy-pdf_extracted.csv", [p.name for p in list_candidates(root)])

    def test_typing_a_wrong_name_asks_again(self):
        root = make_root()
        with mock.patch("builtins.input", side_effect=["clients", "Clients.csv"]):
            self.assertEqual(ask_for_file("File", root / "x", root), root / "data" / "Clients.csv")

    def test_enter_returns_the_default(self):
        root = make_root()
        with mock.patch("builtins.input", return_value=""):
            self.assertEqual(ask_for_file("File", root / "sample.xlsx", root), root / "sample.xlsx")


class PdfRoutingTests(unittest.TestCase):
    def test_clean_py_accepts_a_pdf_and_does_the_whole_job(self):
        tmp = Path(tempfile.mkdtemp())
        pdf = write_sample_pdf(tmp / "register.pdf")
        self.assertEqual(clean.main([str(pdf), "--name", "reg", "--out", str(tmp / "jobs")]), 0)
        job = tmp / "jobs" / "reg"
        self.assertEqual(sorted(p.name for p in job.iterdir()),
                         ["reg_change_report.xlsx", "reg_clean.xlsx", "reg_extracted.csv", "reg_original.pdf"])

    def test_the_users_scenario_a_bare_pdf_name_typed_at_the_prompt(self):
        root = make_root()
        out = root / "jobs"
        with mock.patch.object(clean, "HERE", root), mock.patch.object(clean, "DEFAULT_INPUT", root / "data" / "s.xlsx"), \
                mock.patch.object(pdf_to_csv, "HERE", root), \
                mock.patch("builtins.input", side_effect=["register.pdf", "My Job"]):
            self.assertEqual(clean.main(["--out", str(out)]), 0)
        self.assertTrue((out / "My-Job" / "My-Job_clean.xlsx").exists())

    def test_pdf_to_csv_asks_whether_to_clean_and_obeys(self):
        for answer, expect_clean in (("", True), ("y", True), ("n", False)):
            tmp = Path(tempfile.mkdtemp())
            pdf = write_sample_pdf(tmp / "r.pdf")
            with mock.patch.object(pdf_to_csv, "is_interactive", return_value=True), mock.patch("builtins.input", return_value=answer):
                code = pdf_to_csv.main([str(pdf), "--name", "r", "--out", str(tmp / "jobs")])
            self.assertEqual(code, 0)
            self.assertEqual((tmp / "jobs" / "r" / "r_clean.xlsx").exists(), expect_clean, repr(answer))

    def test_extract_only_never_asks(self):
        tmp = Path(tempfile.mkdtemp())
        pdf = write_sample_pdf(tmp / "r.pdf")
        with mock.patch.object(pdf_to_csv, "is_interactive", return_value=True), \
                mock.patch("builtins.input", side_effect=AssertionError("should not ask")):
            self.assertEqual(pdf_to_csv.main([str(pdf), "--name", "r", "--out", str(tmp / "j"), "--extract-only"]), 0)

    def test_a_csv_given_to_the_pdf_tool_gets_a_clear_message(self):
        tmp = Path(tempfile.mkdtemp())
        csv_file = tmp / "a.csv"
        csv_file.write_text(CSV_TEXT)
        self.assertEqual(pdf_to_csv.main([str(csv_file), "--out", str(tmp / "j")]), 1)


if __name__ == "__main__":
    unittest.main()