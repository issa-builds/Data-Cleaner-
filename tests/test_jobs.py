import csv
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

import clean
from cleaner.jobs import new_job_folder, safe_name

CSV_TEXT = "Customer Name,Phone,City\nJane Doe,0712345678,nairobi\nJohn Roe,722111222,msa\n"


def make_csv(folder, name="client.csv", text=CSV_TEXT, encoding="utf-8"):
    path = Path(folder) / name
    path.write_bytes(text.encode(encoding))
    return path


def run(*args):
    # is_interactive is patched so a developer running the tests in a terminal is never prompted
    with mock.patch("cleaner.jobs.is_interactive", return_value=False):
        return clean.main([str(a) for a in args])


class NamingTests(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(safe_name("Kamau & Sons Q3!"), "Kamau-Sons-Q3")
        self.assertEqual(safe_name("../../etc/passwd"), "etc-passwd")  # a typed name can never escape the folder
        self.assertEqual(safe_name("   "), "job")
        self.assertEqual(safe_name("client_v2"), "client_v2")
        self.assertLessEqual(len(safe_name("x" * 200)), 60)

    def test_new_job_folder_never_reuses_a_folder(self):
        base = Path(tempfile.mkdtemp())
        first = new_job_folder(base, "acme")
        (first / "precious.txt").write_text("keep me")
        second, third = new_job_folder(base, "acme"), new_job_folder(base, "acme")
        self.assertEqual([first.name, second.name, third.name], ["acme", "acme_2", "acme_3"])
        self.assertEqual((first / "precious.txt").read_text(), "keep me")


class JobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "jobs"

    def test_files_are_named_after_the_job(self):
        self.assertEqual(run(make_csv(self.tmp), "--name", "Acme March", "--out", self.out), 0)
        job = self.out / "Acme-March"
        self.assertEqual(sorted(p.name for p in job.iterdir()),
                         ["Acme-March_change_report.xlsx", "Acme-March_clean.xlsx", "Acme-March_original.csv"])

    def test_same_name_twice_keeps_both_and_touches_neither(self):
        src = make_csv(self.tmp)
        run(src, "--name", "acme", "--out", self.out)
        first = self.out / "acme" / "acme_clean.xlsx"
        before = (first.read_bytes(), first.stat().st_mtime_ns)
        run(src, "--name", "acme", "--out", self.out)
        self.assertEqual((first.read_bytes(), first.stat().st_mtime_ns), before)
        self.assertTrue((self.out / "acme_2" / "acme_2_clean.xlsx").exists())

    def test_different_files_get_their_own_jobs_named_from_the_file(self):
        run(make_csv(self.tmp, "alpha.csv"), "--out", self.out)
        run(make_csv(self.tmp, "beta.csv"), "--out", self.out)
        self.assertEqual(sorted(p.name for p in self.out.iterdir() if p.is_dir()), ["alpha", "beta"])

    def test_history_log_gets_one_line_per_job(self):
        src = make_csv(self.tmp)
        run(src, "--name", "one", "--out", self.out)
        run(src, "--name", "two", "--out", self.out)
        with open(self.out / "job_history.csv", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(len(rows), 3)
        self.assertEqual([r[1] for r in rows[1:]], ["one", "two"])
        self.assertEqual(rows[1][2:5], ["client.csv", "2", "2"])

    def test_it_asks_for_the_file_and_the_name(self):
        src = make_csv(self.tmp)
        answers = [f'"{src}"', "Wanjiru Traders / April"]  # quotes, as pasted from Windows
        with mock.patch("builtins.input", side_effect=answers):
            self.assertEqual(clean.main(["--out", str(self.out)]), 0)
        self.assertTrue((self.out / "Wanjiru-Traders-April" / "Wanjiru-Traders-April_clean.xlsx").exists())

    def test_pressing_enter_accepts_the_suggested_name(self):
        src = make_csv(self.tmp, "kibera.csv")
        with mock.patch("builtins.input", side_effect=[str(src), ""]):
            clean.main(["--out", str(self.out)])
        self.assertTrue((self.out / "kibera").is_dir())

    def test_a_bad_file_leaves_no_empty_folder(self):
        bad = make_csv(self.tmp, "bad.csv", "foo,bar\n1,2\n")
        self.assertEqual(run(bad, "--name", "bad", "--out", self.out), 1)
        self.assertFalse(self.out.exists() and any(self.out.iterdir()))

    def test_missing_file(self):
        self.assertEqual(run(self.tmp / "nope.csv", "--out", self.out), 1)


class ClientFileTests(unittest.TestCase):
    def test_windows_encoding_semicolons_and_extra_columns(self):
        tmp = Path(tempfile.mkdtemp())
        text = ("Client ID;Full Name;Mobile;Town;Date Joined;Spend;Notes\r\n"
                "C-001;zoë WANJIRU;0712 345 678;nairobi;05/03/2024;KES 4,500;VIP\r\n"
                "C-002;Brian Otieno;+254 722 111 222;MSA;2024-03-09;3200;\r\n"
                "C-003;ZOË Wanjiru;712345678;Nairobi;05/03/2024;;call back Friday\r\n")
        src = make_csv(tmp, text=text, encoding="cp1252")
        self.assertEqual(run(src, "--name", "c", "--out", tmp / "jobs"), 0)
        out = pd.read_excel(tmp / "jobs" / "c" / "c_clean.xlsx", dtype=str)
        self.assertEqual(list(out["Name"]), ["Zoë Wanjiru", "Brian Otieno"])
        self.assertIn("Client ID", out.columns)
        self.assertEqual(out.loc[0, "Notes"], "VIP")
        report = pd.read_excel(tmp / "jobs" / "c" / "c_change_report.xlsx", sheet_name="Duplicates", dtype=str)
        self.assertIn("call back Friday", report.loc[0, "Conflicts"])  # the dropped note is recorded, not lost


if __name__ == "__main__":
    unittest.main()