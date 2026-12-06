"""Clean a messy customer sheet and write a change report.

    python clean.py                        (shows your files, asks which one, then asks for a job name)
    python clean.py client.csv             (asks for a job name)
    python clean.py client.xlsx --name acme-march
    python clean.py report.pdf             (extracts the table from the PDF first, then cleans it)

Each run is saved in its own folder under output/ and nothing is ever overwritten.
"""
from __future__ import annotations

import argparse
import csv
import io
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from cleaner.jobs import (ask_for_file, choose_name, describe_candidates, find_file, list_candidates,
                          new_job_folder)
from cleaner.pipeline import clean_dataframe
from cleaner.report import write_clean, write_report
from make_messy_data import write_sample

HERE = Path(__file__).resolve().parent  # defaults hang off the script, not the folder you ran it from
DEFAULT_INPUT = HERE / "data" / "messy_customers.xlsx"
DEFAULT_OUT = HERE / "output"
HISTORY_FILE = "job_history.csv"


def read_csv_flexibly(path: Path) -> pd.DataFrame:
    """Client CSVs rarely match what pandas expects. Excel on Windows saves in Windows-1252, and in many
    regions it separates columns with semicolons. Guess both instead of crashing."""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):  # latin-1 accepts any byte, so it is the last resort
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        sep = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    return pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)


def load(path: Path, sheet) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return read_csv_flexibly(path)
    # keep_default_na=False stops pandas from silently turning the text "N/A" into an empty cell.
    return pd.read_excel(path, sheet_name=sheet, dtype=object, keep_default_na=False)


def process(source: Path, sheet=0, dayfirst=True):
    return clean_dataframe(load(source, sheet), dayfirst=dayfirst)


def log_job(job_dir: Path, source: Path, stats: dict) -> None:
    """One line per job in output/job_history.csv, so past jobs can be found later."""
    path = job_dir.parent / HISTORY_FILE
    is_new = not path.exists()
    row = [datetime.now().strftime("%Y-%m-%d %H:%M"), job_dir.name, source.name, stats["rows_in"],
           stats["rows_out"], stats["duplicates_merged"], stats["cells_changed"], stats["needs_review"]]
    try:
        with open(path, "a", newline="", encoding="utf-8-sig" if is_new else "utf-8") as fh:
            writer = csv.writer(fh)
            if is_new:
                writer.writerow(["when", "job", "source file", "rows in", "rows out", "duplicates merged",
                                 "cells changed", "needs review"])
            writer.writerow(row)
    except OSError as exc:  # on Windows this happens when the history file is open in Excel
        print(f"Could not update {path.name} ({exc}). The job itself was saved.", file=sys.stderr)


def save_job(result, source: Path, job_dir: Path, dayfirst=True, copy_original=True):
    name = job_dir.name
    clean_path = job_dir / f"{name}_clean.xlsx"
    report_path = job_dir / f"{name}_change_report.xlsx"
    write_clean(result.clean, clean_path)
    write_report(result, report_path, source.name, dayfirst=dayfirst)
    if copy_original:  # keep the client's file next to its results
        shutil.copy2(source, job_dir / f"{name}_original{source.suffix}")
    log_job(job_dir, source, result.stats)
    return clean_path, report_path


def print_summary(stats: dict, job_dir: Path, wanted_name: str) -> None:
    print(f"{stats['rows_in']} rows in, {stats['rows_out']} rows out "
          f"({stats['blank_rows']} blank removed, {stats['duplicates_merged']} duplicates merged).")
    print(f"{stats['cells_changed']} cells changed, {stats['needs_review']} items need a human look.")
    if job_dir.name != wanted_name:
        print(f"A job called '{wanted_name}' already existed, so this one is '{job_dir.name}'. Nothing was overwritten.")
    print(f"Saved in: {job_dir}")


def clean_pdf(source: Path, args, asked_for_file: bool) -> int:
    try:
        import pdf_to_csv  # imported here so Excel and CSV jobs never need pdfplumber
    except ImportError:
        print("Reading PDFs needs pdfplumber. Install it with: pip install pdfplumber", file=sys.stderr)
        return 1
    print("This is a PDF, so I will pull the table out of it first.")
    argv = [str(source), "--clean", "--out", str(args.out)]
    if args.name:
        argv += ["--name", args.name]
    if args.monthfirst:
        argv.append("--monthfirst")
    return pdf_to_csv.main(argv, ask_name=asked_for_file)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Clean a customer sheet (xlsx, csv or a text-based PDF).")
    p.add_argument("input", type=Path, nargs="?", help="xlsx, csv or pdf file. Leave out to be asked")
    p.add_argument("--name", help="name for this job. It becomes the folder name and the file names")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder that holds all jobs (default: output)")
    p.add_argument("--sheet", default=0, help="sheet name or index for Excel files (default: first)")
    p.add_argument("--monthfirst", action="store_true", help="read 03/04/2024 as March 4 instead of 3 April")
    args = p.parse_args(argv)
    dayfirst = not args.monthfirst

    asked_for_file = args.input is None
    if asked_for_file:
        source = ask_for_file("File to clean", DEFAULT_INPUT, HERE)
    else:
        source = find_file(str(args.input), HERE) or args.input
    if source == DEFAULT_INPUT and not source.exists():
        write_sample(source)
        print(f"Created the sample file {source}")
    if not source.exists():
        print(f"File not found: {source}", file=sys.stderr)
        if list_candidates(HERE):
            print("Files I can see:\n" + describe_candidates(HERE), file=sys.stderr)
        return 1
    if source.suffix.lower() == ".pdf":
        return clean_pdf(source, args, asked_for_file)
    try:
        result = process(source, args.sheet, dayfirst)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    # Named only after the file has been read, so a bad file never leaves an empty folder behind.
    name = choose_name(args.name, source.stem, always_ask=asked_for_file)
    job_dir = new_job_folder(args.out, name)
    save_job(result, source, job_dir, dayfirst)
    print_summary(result.stats, job_dir, name)
    return 0


if __name__ == "__main__":
    sys.exit(main())