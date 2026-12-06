"""Writes data/messy_customers.pdf, the sample sheet printed the way an accounts office would print it.

Same invented customers as make_messy_data.py, but now as a PDF: a letterhead, a ruled table that runs
over two pages with the header repeated, emails that wrap inside their cells, and a totals line.
"""
from datetime import date, datetime, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from make_messy_data import build_rows

HEADERS = ["Customer Name", "Email", "Phone", "City", "Signup Date", "Total Spend (KES)"]


def _as_text(row):
    """Everything in a PDF is text, so dates and numbers are printed the way Excel would show them."""
    out = []
    for i, value in enumerate(row):
        if value is None:
            out.append("")
        elif isinstance(value, datetime):
            out.append(value.strftime("%d %b %Y"))
        elif i == 4 and isinstance(value, int):  # an Excel serial number, printed as a date
            out.append((date(1899, 12, 30) + timedelta(days=value)).strftime("%d-%b-%Y"))
        else:
            out.append(str(value))
    return out


def printable_rows():
    return [_as_text(r) for r in build_rows() if any(v is not None for v in r)]


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(18 * mm, 10 * mm, "Customer Register  |  Confidential")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def write_sample_pdf(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=8, leading=10)
    head = ParagraphStyle("head", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")

    rows = printable_rows()
    data = [[Paragraph(h, head) for h in HEADERS]]
    data += [[Paragraph(c, cell) for c in r] for r in rows]
    table = Table(data, colWidths=[27 * mm, 38 * mm, 29 * mm, 20 * mm, 27 * mm, 26 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title="Customer Register")
    doc.build([
        Paragraph("Customer Register", styles["Title"]),
        Paragraph("Branch: Nairobi HQ &nbsp;|&nbsp; Printed: 12 Nov 2024 &nbsp;|&nbsp; Prepared by: Accounts",
                  styles["Normal"]),
        Spacer(1, 8 * mm),
        table,
        Spacer(1, 6 * mm),
        Paragraph(f"Total customers listed: {len(rows)}", styles["Normal"]),
        Paragraph("Amounts are in KES. Dates are as entered by the branch.", styles["Italic"]),
    ], onFirstPage=_footer, onLaterPages=_footer)
    return path


if __name__ == "__main__":
    print(f"Wrote {write_sample_pdf(Path(__file__).parent / 'data' / 'messy_customers.pdf')}")