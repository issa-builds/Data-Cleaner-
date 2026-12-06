from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

from .normalizers import (is_blank, normalize_city, normalize_email, normalize_name,
                          normalize_phone, parse_amount, parse_date)

FIELDS = ["name", "email", "phone", "city", "signup_date", "amount"]
LABELS = {"name": "Name", "email": "Email", "phone": "Phone", "city": "City",
          "signup_date": "Signup Date", "amount": "Total Spend (KES)"}
RULES = {"name": "Name tidied", "email": "Email trimmed and lowercased", "phone": "Phone to +254 format",
         "city": "City standardised", "signup_date": "Date to YYYY-MM-DD", "amount": "Spend to number"}
CLEARED = "Invalid value cleared"

HEADER_ALIASES = {
    "name": {"customer name", "name", "full name", "customer"},
    "email": {"email", "e-mail", "email address"},
    "phone": {"phone", "phone number", "mobile", "tel", "telephone"},
    "city": {"city", "town", "location"},
    "signup_date": {"signup date", "sign up date", "date joined", "joined", "date"},
    "amount": {"total spend (kes)", "amount (kes)", "total spend", "amount", "spend"},
}


@dataclass
class Result:
    clean: pd.DataFrame
    changes: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)
    review: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)


def _text(value) -> str:
    if is_blank(value):
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _map_columns(df: pd.DataFrame) -> dict:
    found = {}
    for col in df.columns:
        key = str(col).strip().lower()
        for fld, aliases in HEADER_ALIASES.items():
            if key in aliases and fld not in found:
                found[fld] = col
    if not found:
        raise ValueError("No recognisable columns. The file has: " + ", ".join(str(c) for c in df.columns)
                         + ". Expected headers like Customer Name, Email, Phone, City, Signup Date. "
                         "Add this file's header names to HEADER_ALIASES in cleaner/pipeline.py.")
    return found


def clean_dataframe(raw: pd.DataFrame, dayfirst: bool = True) -> Result:
    cols = _map_columns(raw)
    extra_cols = [c for c in raw.columns if c not in cols.values()]  # IDs, notes: carried through untouched
    changes, review, records = [], [], []
    blank_rows = 0

    def flag(row, fld, value, issue):
        review.append({"row": row, "column": LABELS[fld], "value": _text(value), "issue": issue})

    for pos, row in enumerate(raw.to_dict("records")):
        xl_row = pos + 2  # header is row 1 in the spreadsheet
        if all(is_blank(v) for v in row.values()):
            blank_rows += 1
            changes.append({"row": xl_row, "column": "(whole row)", "before": "", "after": "removed",
                            "rule": "Blank row removed"})
            continue

        before = {f: row.get(cols[f]) if f in cols else None for f in FIELDS}
        rec = {"row": xl_row, "extras": {c: None if is_blank(row.get(c)) else row.get(c) for c in extra_cols}}

        rec["name"] = normalize_name(before["name"])
        rec["email"], problem = normalize_email(before["email"])
        if problem:
            flag(xl_row, "email", before["email"], problem)
        rec["phone"], problem = normalize_phone(before["phone"])
        if problem:
            flag(xl_row, "phone", before["phone"], problem)
        rec["city"], problem = normalize_city(before["city"])
        if problem:
            flag(xl_row, "city", before["city"], problem + ". Kept as typed, in title case.")
        rec["amount"], problem = parse_amount(before["amount"])
        if problem:
            flag(xl_row, "amount", before["amount"], problem)

        parsed, note = parse_date(before["signup_date"], dayfirst)
        rec["signup_date"] = parsed
        if parsed is None and note:
            flag(xl_row, "signup_date", before["signup_date"], note)
        elif note == "ambiguous":
            flag(xl_row, "signup_date", before["signup_date"],
                 f"Ambiguous date. Read as {'DD/MM' if dayfirst else 'MM/DD'}: {parsed.isoformat()}")
        elif note == "swapped":
            flag(xl_row, "signup_date", before["signup_date"],
                 f"Preferred order was impossible, so day and month were swapped: {parsed.isoformat()}")
        elif parsed and (parsed > date.today() or parsed.year < 2000):
            flag(xl_row, "signup_date", before["signup_date"], "Date is in the future or before 2000")

        for f in FIELDS:
            old, new = _text(before[f]), _text(rec[f])
            if old != new:
                rule = CLEARED if rec[f] is None else RULES[f]
                changes.append({"row": xl_row, "column": LABELS[f], "before": old, "after": new, "rule": rule})
        records.append(rec)

    survivors, duplicates = _merge_duplicates(records, changes, review)

    def out_name(col):  # an extra column that happens to share a name with one of ours must not overwrite it
        return f"{col} (original)" if str(col) in LABELS.values() else str(col)

    clean = pd.DataFrame(
        [{**{LABELS[f]: r[f] for f in FIELDS}, **{out_name(c): v for c, v in r["extras"].items()}} for r in survivors],
        columns=[LABELS[f] for f in FIELDS] + [out_name(c) for c in extra_cols],
    )
    by_rule = Counter(c["rule"] for c in changes if c["column"] != "(whole row)")
    stats = {
        "rows_in": len(raw),
        "blank_rows": blank_rows,
        "duplicates_merged": len(duplicates),
        "rows_out": len(survivors),
        "cells_changed": sum(by_rule.values()),
        "needs_review": len(review),
        "by_rule": dict(by_rule),
    }
    return Result(clean=clean, changes=changes, duplicates=duplicates, review=review, stats=stats)


def _merge_duplicates(records, changes, review):
    n = len(records)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(j)] = find(i)

    by_email, by_phone_name, by_phone = {}, {}, {}
    for i, r in enumerate(records):
        name_key = (r["name"] or "").lower()
        if r["email"]:
            union(by_email.setdefault(r["email"], i), i)
        if r["phone"]:
            by_phone.setdefault(r["phone"], []).append(i)
            if name_key:
                union(by_phone_name.setdefault((r["phone"], name_key), i), i)

    # A phone alone is not proof. Families and shops share numbers, so different names stay separate.
    for phone, idxs in by_phone.items():
        first = idxs[0]
        for other in idxs[1:]:
            if find(other) != find(first):
                review.append({"row": records[other]["row"], "column": "Phone", "value": phone,
                               "issue": f"Same phone as row {records[first]['row']} ({records[first]['name']}) "
                                        f"but a different name. Not merged."})

    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    survivors, duplicates = [], []
    for members in groups.values():
        if len(members) == 1:
            survivors.append(records[members[0]])
            continue
        filled = lambda idx: sum(1 for f in FIELDS if records[idx][f] is not None)
        keep = max(members, key=lambda idx: (filled(idx), -idx))  # most complete wins, earliest on a tie
        kept = records[keep]
        for idx in members:
            if idx == keep:
                continue
            other = records[idx]
            reasons = []
            if other["email"] and other["email"] == kept["email"]:
                reasons.append("email")
            if other["phone"] and other["phone"] == kept["phone"] and (other["name"] or "").lower() == (kept["name"] or "").lower():
                reasons.append("phone + name")
            filled_fields, conflicts = [], []
            for f in FIELDS:
                if kept[f] is None and other[f] is not None:
                    kept[f] = other[f]
                    filled_fields.append(LABELS[f])
                    changes.append({"row": kept["row"], "column": LABELS[f], "before": "",
                                    "after": _text(other[f]), "rule": f"Filled from duplicate row {other['row']}"})
                elif other[f] is not None and _text(other[f]).lower() != _text(kept[f]).lower():
                    conflicts.append(f"{LABELS[f]}: kept {_text(kept[f])}, dropped {_text(other[f])}")
            for col, value in other["extras"].items():
                mine = kept["extras"].get(col)
                if mine is None and value is not None:
                    kept["extras"][col] = value
                    filled_fields.append(str(col))
                    changes.append({"row": kept["row"], "column": str(col), "before": "", "after": _text(value),
                                    "rule": f"Filled from duplicate row {other['row']}"})
                elif value is not None and _text(value).lower() != _text(mine).lower():
                    conflicts.append(f"{col}: kept {_text(mine)}, dropped {_text(value)}")
            duplicates.append({
                "kept_row": kept["row"], "removed_row": other["row"],
                "matched_on": ", ".join(reasons) or "linked through another duplicate",
                "filled": ", ".join(filled_fields), "conflicts": "; ".join(conflicts),
            })
        survivors.append(kept)

    survivors.sort(key=lambda r: r["row"])
    duplicates.sort(key=lambda d: d["removed_row"])
    return survivors, duplicates