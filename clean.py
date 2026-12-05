"""Clean a messy customer sheet and write a change report.

    python clean.py                      (cleans the bundled sample)
    python clean.py path/to/your.xlsx
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from cleaner.pipeline import clean_dataframe
from cleaner.report import write_clean, write_report
from make_messy_data import write_sample

HERE = Path(__file__).resolve().parent  # defaults hang off the script, not the folder you ran it from
DEFAULT_INPUT = HERE / "data" / "messy_customers.xlsx"


def load(path: Path, sheet) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    # keep_default_na=False stops pandas from silently turning the text "N/A" into an empty cell.
    return pd.read_excel(path, sheet_name=sheet, dtype=object, keep_default_na=False)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Clean a customer sheet (xlsx or csv).")
    p.add_argument("input", type=Path, nargs="?", default=DEFAULT_INPUT,
                   help="xlsx or csv file (default: the bundled messy sample)")
    p.add_argument("--out", type=Path, default=HERE / "output", help="output folder (default: output)")
    p.add_argument("--sheet", default=0, help="sheet name or index for Excel files (default: first)")
    p.add_argument("--monthfirst", action="store_true", help="read 03/04/2024 as March 4 instead of 3 April")
    args = p.parse_args(argv)

    if args.input == DEFAULT_INPUT and not args.input.exists():
        write_sample(args.input)  # lets a bare "Run" button work in phone IDEs that cannot pass arguments
        print(f"Created the sample file {args.input}")
    if not args.input.exists():
        print(f"File not found: {args.input}", file=sys.stderr)
        return 1
    try:
        result = clean_dataframe(load(args.input, args.sheet), dayfirst=not args.monthfirst)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    clean_path = args.out / f"{args.input.stem}_clean.xlsx"
    report_path = args.out / f"{args.input.stem}_change_report.xlsx"
    write_clean(result.clean, clean_path)
    write_report(result, report_path, args.input.name, dayfirst=not args.monthfirst)

    s = result.stats
    print(f"{s['rows_in']} rows in, {s['rows_out']} rows out "
          f"({s['blank_rows']} blank removed, {s['duplicates_merged']} duplicates merged).")
    print(f"{s['cells_changed']} cells changed, {s['needs_review']} items need a human look.")
    print(f"Clean file:    {clean_path}")
    print(f"Change report: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())