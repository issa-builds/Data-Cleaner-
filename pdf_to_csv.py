"""Turn a table inside a text-based PDF into a CSV the cleaner can read.

    python pdf_to_csv.py                     (asks which PDF, then asks for a job name)
    python pdf_to_csv.py report.pdf
    python pdf_to_csv.py report.pdf --clean --name acme-march  (extract, then clean in one go)

Scanned PDFs (pages that are pictures) have no text to read. They need OCR first.
"""
from __future__ import annotations

import argparse
import csv
import re
import shutil
import sys
from pathlib import Path

import pdfplumber

from cleaner.jobs import ask_for_file, ask_yes_no, choose_name, find_file, is_interactive, new_job_folder

HERE = Path(__file__).resolve().parent
DEFAULT_INPUT = HERE / "data" / "messy_customers.pdf"
DEFAULT_OUT = HERE / "output"

RULED = {"vertical_strategy": "lines", "horizontal_strategy": "lines"}      # tables drawn with grid lines
UNRULED = {"vertical_strategy": "text", "horizontal_strategy": "text"}      # tables laid out by spacing only


class NoTextLayer(Exception):
    pass


class NoTableFound(Exception):
    pass


def _cell(value) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if "@" in text:
        text = text.replace(" ", "")  # an email never contains a space, so a gap means the cell wrapped
    return text


def _ruled_rows(page):
    return [row for table in page.extract_tables(RULED) for row in table]


def _unruled_rows(page):
    """Two passes. The first finds where the columns start. The second re-reads the page with those
    columns fixed, because on its own the text strategy guesses the last column's right edge too short
    and clips long headers ("Total Sp")."""
    found = page.find_tables(UNRULED)
    if not found:
        return []
    table = max(found, key=lambda t: len(t.cells))
    starts = sorted({cell[0] for cell in table.cells})
    right = max((w["x1"] for w in page.extract_words()), default=page.width) + 1
    settings = {"vertical_strategy": "explicit", "explicit_vertical_lines": starts + [right],
                "horizontal_strategy": "text"}
    return [row for t in page.extract_tables(settings) for row in t]


def extract_pages(path, pages=None):
    """Raw table rows for each page. `pages` is a list of 1-based page numbers, or None for all."""
    with pdfplumber.open(path) as pdf:
        if pages and (min(pages) < 1 or max(pages) > len(pdf.pages)):
            raise ValueError(f"This PDF has {len(pdf.pages)} page(s). Pick pages between 1 and {len(pdf.pages)}.")
        chosen = [pdf.pages[n - 1] for n in pages] if pages else pdf.pages
        if not any(p.chars for p in chosen):
            raise NoTextLayer(str(path))
        # Ruled tables first. Only fall back to spacing-based detection if no page has a grid at all,
        # otherwise a page of ordinary paragraphs would be misread as a table.
        for ruled in (True, False):
            per_page = [_ruled_rows(p) if ruled else _unruled_rows(p) for p in chosen]
            if any(per_page):
                return per_page
    raise NoTableFound(str(path))


def merge_pages(per_page):
    """Join the pages into one header plus rows. Returns (header, rows, stats)."""
    cleaned = [[[_cell(c) for c in row] for row in rows] for rows in per_page]
    flat = [row for rows in cleaned for row in rows if any(row)]
    width = max(len(r) for r in flat)
    # The header is the first row that fills at least half the columns. Titles above it have one or two cells.
    header = next(r for r in flat if sum(1 for c in r if c) >= max(2, width // 2))

    stats = {"pages": len(per_page), "repeated_headers": 0, "ragged": 0, "skipped": []}
    rows, seen_header = [], False
    for row in flat:
        if not seen_header:
            seen_header = row is header
            continue  # everything before the header is letterhead, and the header itself is kept separately
        if [c.lower() for c in row] == [c.lower() for c in header]:
            stats["repeated_headers"] += 1
            continue
        if sum(1 for c in row if c) <= 1 and len(header) >= 4:  # "Total customers: 29", footnotes
            stats["skipped"].append(" ".join(row).strip())
            continue
        if len(row) != len(header):
            stats["ragged"] += 1
            row = (row + [""] * len(header))[:len(header)]
        rows.append(row)
    return header, rows, stats


def read_pdf_table(path, pages=None):
    return merge_pages(extract_pages(path, pages))


def write_csv(header, rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def parse_pages(spec):
    pages = []
    for part in spec.split(","):
        first, _, last = part.strip().partition("-")
        pages.extend(range(int(first), int(last or first) + 1))
    return pages


def main(argv=None, ask_name: bool = False) -> int:
    p = argparse.ArgumentParser(description="Extract a table from a text-based PDF into a CSV.")
    p.add_argument("pdf", type=Path, nargs="?", help="the PDF. Leave out to be asked")
    p.add_argument("--name", help="name for this job. It becomes the folder name and the file names")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder that holds all jobs (default: output)")
    p.add_argument("--pages", help='only these pages, for example "2" or "1-3,5"')
    p.add_argument("--clean", action="store_true", help="run the cleaner on the extracted CSV, without asking")
    p.add_argument("--extract-only", action="store_true", help="only extract the CSV, without asking")
    p.add_argument("--monthfirst", action="store_true", help="with --clean: read 03/04/2024 as March 4")
    args = p.parse_args(argv)

    asked_for_file = args.pdf is None
    pdf = ask_for_file("PDF to read", DEFAULT_INPUT, HERE) if asked_for_file else (find_file(str(args.pdf), HERE) or args.pdf)
    if pdf == DEFAULT_INPUT and not pdf.exists():
        from make_messy_pdf import write_sample_pdf  # imported here so reportlab is only needed for the sample
        write_sample_pdf(pdf)
        print(f"Created the sample file {pdf}")
    if not pdf.exists():
        print(f"File not found: {pdf}", file=sys.stderr)
        return 1
    if pdf.suffix.lower() != ".pdf":
        print(f"{pdf.name} is not a PDF. Use clean.py for Excel and CSV files.", file=sys.stderr)
        return 1

    try:
        pages = parse_pages(args.pages) if args.pages else None
        header, rows, stats = read_pdf_table(pdf, pages)
    except NoTextLayer:
        print("This PDF has no text layer, so it is probably scanned. There is nothing to extract without OCR.\n"
              "Test: try highlighting a word in a PDF viewer. If you cannot, it is a picture.", file=sys.stderr)
        return 2
    except NoTableFound:
        print("I found text but no table in this PDF.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    name = choose_name(args.name, pdf.stem, always_ask=asked_for_file or ask_name)
    job_dir = new_job_folder(args.out, name)
    csv_path = write_csv(header, rows, job_dir / f"{job_dir.name}_extracted.csv")
    shutil.copy2(pdf, job_dir / f"{job_dir.name}_original.pdf")

    print(f"Read {stats['pages']} page(s): {len(rows)} rows, {len(header)} columns.")
    if stats["repeated_headers"]:
        print(f"Removed {stats['repeated_headers']} repeated header row(s).")
    if stats["skipped"]:
        print(f"Skipped {len(stats['skipped'])} note line(s), for example: {stats['skipped'][0]!r}")
    if stats["ragged"]:
        print(f"Warning: {stats['ragged']} row(s) had a different number of cells and were padded. Check them.")

    if args.clean:
        want_clean = True
    elif args.extract_only:
        want_clean = False
    elif asked_for_file or ask_name or is_interactive():
        want_clean = ask_yes_no("Clean the extracted table now?", default=True)
    else:
        want_clean = False

    if want_clean:
        import clean  # same folder
        print("Note: row numbers in the change report refer to rows of the extracted CSV, not to the PDF.")
        try:
            result = clean.process(csv_path, dayfirst=not args.monthfirst)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        clean.save_job(result, csv_path, job_dir, dayfirst=not args.monthfirst, copy_original=False)
        clean.print_summary(result.stats, job_dir, name)
    else:
        if job_dir.name != name:
            print(f"A job called '{name}' already existed, so this one is '{job_dir.name}'. Nothing was overwritten.")
        print(f"Saved in: {job_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())