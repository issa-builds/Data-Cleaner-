"""One function per messy field. Each returns the cleaned value plus a note when something needs a human."""
from __future__ import annotations

import numbers
import re
from datetime import date, datetime, timedelta

import pandas as pd

# Extend this when a client's data has its own spellings.
CITY_ALIASES = {
    "Nairobi": {"nairobi", "nbi", "nai", "nrb"},
    "Mombasa": {"mombasa", "msa", "mba"},
    "Kisumu": {"kisumu", "ksm"},
    "Nakuru": {"nakuru", "nku"},
    "Eldoret": {"eldoret", "eld"},
    "Machakos": {"machakos"},
}
_CITY_LOOKUP = {alias: city for city, aliases in CITY_ALIASES.items() for alias in aliases}

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_NUMERIC_DATE = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})$")
_TEXT_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y",
                      "%B %d, %Y", "%b %d %Y", "%d-%b-%Y", "%d-%b-%y")
_EXCEL_EPOCH = date(1899, 12, 30)


def is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def normalize_phone(raw):
    """Kenyan mobile to +254XXXXXXXXX. Returns (value, problem)."""
    if is_blank(raw):
        return None, None
    text = str(raw).strip()
    if re.fullmatch(r"\d+\.0", text):  # Excel hands back 712345678 as 712345678.0
        text = text[:-2]
    digits = re.sub(r"\D", "", text)
    if digits.startswith("00254"):
        digits = digits[5:]
    elif digits.startswith("254"):
        digits = digits[3:]
    digits = digits.lstrip("0")
    # Mobile numbers are 9 digits after the country code and start with 7 or 1 (07xx and 01xx ranges).
    if len(digits) == 9 and digits[0] in "17":
        return "+254" + digits, None
    return None, "Not a valid Kenyan mobile number"


def normalize_email(raw):
    if is_blank(raw):
        return None, None
    email = str(raw).strip().lower()
    if _EMAIL.match(email):
        return email, None
    return None, "Invalid email address"


def _cap(word: str) -> str:
    if "-" in word:
        return "-".join(_cap(p) for p in word.split("-"))
    if "'" in word:
        return "'".join(p.capitalize() for p in word.split("'"))
    return word.capitalize()


def normalize_name(raw):
    if is_blank(raw):
        return None
    name = re.sub(r"\s+", " ", str(raw)).strip()
    if "," in name:  # "Njeri, Mary" -> "Mary Njeri"
        last, first = (p.strip() for p in name.split(",", 1))
        name = f"{first} {last}".strip()
    # Fix a word only if it is all lowercase or all uppercase. Mixed case such as McDonald is left alone.
    return " ".join(_cap(w) if w.islower() or w.isupper() else w for w in name.split(" "))


def normalize_city(raw):
    if is_blank(raw):
        return None, None
    key = re.sub(r"[^a-z ]", "", str(raw).lower()).strip()
    if key in _CITY_LOOKUP:
        return _CITY_LOOKUP[key], None
    return str(raw).strip().title(), "City is not in the known list"


def parse_amount(raw):
    if is_blank(raw):
        return None, None
    if isinstance(raw, numbers.Real) and not isinstance(raw, bool):
        return float(raw), None
    match = re.search(r"-?\d+(?:\.\d+)?", str(raw).replace(",", ""))
    if not match:
        return None, "No number found in amount"
    return float(match.group()), None


def parse_date(raw, dayfirst=True):
    """Returns (date, note). Notes: 'serial', 'ambiguous', 'swapped', or a problem when date is None."""
    if is_blank(raw):
        return None, None
    if isinstance(raw, datetime):
        return raw.date(), None
    if isinstance(raw, date):
        return raw, None
    if isinstance(raw, numbers.Real) and not isinstance(raw, bool):
        if 20000 <= raw <= 80000:
            return _EXCEL_EPOCH + timedelta(days=int(raw)), "serial"
        return None, "Unrecognised date"

    text = str(raw).strip()
    match = _NUMERIC_DATE.match(text)
    if match:
        a, b, y = int(match[1]), int(match[2]), match[3]
        year = int(y) + 2000 if len(y) == 2 else int(y)
        first, second = (a, b) if dayfirst else (b, a)  # (day, month) under the chosen policy
        for day, month, swapped in ((first, second, False), (second, first, True)):
            try:
                parsed = date(year, month, day)
            except ValueError:
                continue
            if swapped:
                return parsed, "swapped"
            if a <= 12 and b <= 12 and a != b:
                return parsed, "ambiguous"
            return parsed, None
        return None, "Impossible date"

    for fmt in _TEXT_DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date(), None
        except ValueError:
            pass
    return None, "Unrecognised date format"