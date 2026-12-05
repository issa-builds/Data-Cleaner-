from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = Font(name="Arial", size=10)
BOLD = Font(name="Arial", size=10, bold=True)
HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", start_color="1F3A5F")


def _style_header(ws, row=1):
    for cell in ws[row]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        cell.alignment = Alignment(vertical="center")


def _fit_columns(ws, cap=60):
    for col in ws.columns:
        longest = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(longest + 2, 10), cap)


def _table(ws, headers, rows, empty_note):
    ws.append(headers)
    _style_header(ws)
    for r in rows or [[empty_note] + [""] * (len(headers) - 1)]:
        ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = BASE
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    _fit_columns(ws)


def write_clean(df, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Clean"
    ws.append(list(df.columns))
    _style_header(ws)
    for rec in df.itertuples(index=False):
        ws.append([None if v is None or v != v else v for v in rec])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = BASE
        row[2].number_format = "@"   # keep "+254..." as text so Excel never turns it into a number
        row[4].number_format = "yyyy-mm-dd"
        row[5].number_format = "#,##0"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    _fit_columns(ws)
    wb.save(path)


def write_report(result, path, source_name, dayfirst):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    s = result.stats
    wb = Workbook()

    ws = wb.active
    ws.title = "Summary"
    ws["A1"], ws["A1"].font = "Data cleaning report", Font(name="Arial", size=14, bold=True)
    ws["A2"], ws["A2"].font = f"Source file: {source_name}", BASE
    ws["A3"], ws["A3"].font = f"Run date: {date.today().isoformat()}", BASE
    ws["A4"], ws["A4"].font = (f"Dates written with slashes were read as {'DD/MM/YYYY' if dayfirst else 'MM/DD/YYYY'}. "
                                "Ambiguous ones are listed on the Needs Review sheet."), BASE
    ws.append([])
    ws.append(["Metric", "Count"])
    _style_header(ws, ws.max_row)
    for label, key in (("Rows in source", "rows_in"), ("Blank rows removed", "blank_rows"),
                       ("Duplicate rows merged", "duplicates_merged"), ("Rows in clean file", "rows_out"),
                       ("Cells changed", "cells_changed"), ("Items needing review", "needs_review")):
        ws.append([label, s[key]])
    ws.append([])
    ws.append(["Changes by rule", "Cells"])
    _style_header(ws, ws.max_row)
    for rule, count in sorted(s["by_rule"].items(), key=lambda kv: -kv[1]):
        ws.append([rule, count])
    for row in ws.iter_rows(min_row=6):
        for c in row:
            if c.font != HEADER_FONT:
                c.font = BASE
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 10

    _table(wb.create_sheet("Changes"), ["Source row", "Column", "Before", "After", "Rule"],
           [[c["row"], c["column"], c["before"], c["after"], c["rule"]]
            for c in sorted(result.changes, key=lambda c: c["row"])], "No changes")
    _table(wb.create_sheet("Duplicates"), ["Kept row", "Removed row", "Matched on", "Filled into kept row", "Conflicts"],
           [[d["kept_row"], d["removed_row"], d["matched_on"], d["filled"], d["conflicts"]]
            for d in result.duplicates], "No duplicates")
    _table(wb.create_sheet("Needs Review"), ["Source row", "Column", "Value", "Issue"],
           [[r["row"], r["column"], r["value"], r["issue"]]
            for r in sorted(result.review, key=lambda r: r["row"])], "Nothing to review")
    wb.save(path)