# Customer Data Cleaner

Turns a messy customer spreadsheet into a clean one, and tells you exactly what it changed.

| Before | After |
| --- | --- |
| ![Messy input](docs/before.png) | ![Clean output](docs/after.png) |

## Features

- Phones in any shape (`0712...`, `712...`, `+254 712...`, `(0712) 345678`) become `+254712345678`. Numbers that can't be valid are cleared and listed for review.

- Mixed date formats become real Excel dates in `YYYY-MM-DD`. That includes text dates, Excel serial numbers and day-first slash dates.

- Names are trimmed and fixed to proper case. "Njeri, Mary" becomes "Mary Njeri". Mixed-case names like McDonald are left alone.

- City spellings (`nbi`, `NRB`, `nairobi `) collapse to one name.

- Spend such as `KES 12,500` or `Ksh. 15,200` becomes a plain number.

- Duplicates are merged by email, or by phone plus name. The most complete row is kept and gaps are filled from the others.

- A shared phone with different names is not merged. It goes on the review list instead.

- Every change is logged with its source row, the before value and the after value.

![Change report summary](docs/report.png)

## Install and run

```bash
git clone https://github.com/YOUR-USERNAME/data-cleaner.git
cd data-cleaner
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python make_messy_data.py        # builds data/messy_customers.xlsx
python clean.py data/messy_customers.xlsx
```

Use your own file by passing its path. CSV works too.

```
--out FOLDER    where the results go (default: output)
--sheet NAME    sheet name or index for Excel files (default: first)
--monthfirst    read 03/04/2024 as March 4 instead of 3 April
```

Slash dates are read as day first by default, which is the Kenyan convention. Dates that could be read both ways are listed on the Needs Review sheet.

## Sample input and output

Input row from `data/messy_customers.xlsx`:

```
Customer Name    Email                Phone      City     Signup Date   Total Spend (KES)
  john   KAMAU   JKamau@Yahoo.com     722456789  nairobi  18/03/2024    8300
```

Output row in `output/messy_customers_clean.xlsx`:

```
Name        Email               Phone          City     Signup Date  Total Spend (KES)
John Kamau  jkamau@yahoo.com    +254722456789  Nairobi  2024-03-18   8,300
```

The change report `output/messy_customers_change_report.xlsx` has four sheets:

- **Summary:** row counts and changes per rule.
- **Changes:** every edited cell, for example `Row 3, Phone, 722456789 -> +254722456789`.
- **Duplicates:** which row was kept, which was removed, why, and any conflicting values.
- **Needs Review:** ambiguous dates, invalid emails or phones, unknown cities and shared phone numbers.

The sample file has 30 rows. The run gives 24 clean rows, 63 cells changed and 9 items for a human to check.

## Decisions worth knowing

- Invalid emails and phones are cleared in the clean file, but the original value stays on the Needs Review sheet. Nothing is lost and nothing wrong gets mail-merged.

- Phones are stored as text so Excel never drops the plus sign.

- Unknown cities are kept as typed. Add new spellings in `CITY_ALIASES` in `cleaner/normalizers.py`.

## Tests

```bash
python -m unittest discover -s tests -t .
```