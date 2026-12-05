"""Writes data/messy_customers.xlsx, a deliberately dirty sheet to clean.

Every row below is invented. Each one breaks a rule the cleaner has to handle.
"""
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook


def _serial(y, m, d):
    return (date(y, m, d) - date(1899, 12, 30)).days  # how Excel stores a date as a plain number


def build_rows():
    return [
        ("Grace Wanjiku", "grace.wanjiku@gmail.com", "0712345678", "Nairobi", "2024-03-05", "KES 12,500"),
        ("  john   KAMAU ", "JKamau@Yahoo.com ", 722456789, "nairobi", "18/03/2024", "8300"),
        ("njeri, mary", "mary.njeri@outlook.com", "+254733567890", "NAKURU", datetime(2024, 4, 2), "Ksh. 15,200"),
        ("Peter Otieno", "p.otieno@gmail.com", "0701 678 901", "Kisumu", "21-Apr-24", 4100),
        ("AMINA HASSAN", "amina.hassan@gmail.com", "110789012", "Msa", "May 9, 2024", "22000.00"),
        ("David Mutua", "dmutua@company.co.ke", "254745890123", "Machakos", _serial(2024, 5, 27), "KES 9,750"),
        ("Faith Chebet", "faith.chebet@gmail.com", "0756-901-234", "Eldoret", "11/06/2024", "6,400"),
        ("brian odhiambo", "brian.o@gmail.com", "(0768) 012345", "kisumu ", "2024-06-30", 3200),
        ("Lucy Wambui", "lucy.wambui@gmail", "0779123456", "Nairobi", "12/07/2024", "KES 18,900"),
        ("Samuel Kiprop", "skiprop@gmail.com", "07902345", "Eldoret", "2024-07-19", 5600),
        ("Esther Akinyi", "esther.akinyi@gmail.com", "0113345678", "Kisumu", "July 24, 2024", 7100),
        ("Hassan Ali", "hassan.ali@gmail.com", "N/A", "Mombasa", "2024-08-02", "Ksh 2,300"),
        ("Joseph Mwangi", "jmwangi@gmail.com", "0723456780", "Nakuru", "05.08.2024", 10400),
        ("Caroline Atieno", "c.atieno@gmail.com", 700123456, "Kisumu", "2024-08-15", None),
        ("Patrick O'Neill", "patrick.oneill@gmail.com", "0734567891", "Nairobi", "2024-08-28", 14800),
        ("Daniel Kimani", "dkimani@gmail.com", "+254 745 678 902", "Nairobi", "31/08/2024", 6900),
        ("Ruth Chepkoech", "ruth.c@gmail.com", "0756789013", "Nakuru", _serial(2024, 9, 6), 5300),
        ("Michael Ouma", "mouma@gmail.com", "0767890124", "Kisumu", "2024-09-14", "KES 11,200"),
        ("sharon achieng", "sharon.achieng@gmail.com", "0778901235", "Mombasa", "09/15/2024", 8800),
        ("Isaac Njoroge", "inj@gmail.com", "0789012346", "Nairobi", "2024-10-01", 7800),
        ("Nancy Wairimu", "nancy.w@gmail.com", "0790123457", "Thika", "2024-10-09", 4500),
        ("Victor Rotich", "victor.rotich@gmail.com", "0701234568", "Eldoret", "2024-10-22", "KES 9,100"),
        ("Janet Muthoni", "janet.m@gmail.com", "0712 987 654", "NRB", "22/10/2024", 6200),
        # Re-entered customers
        ("GRACE WANJIKU", "Grace.Wanjiku@gmail.com ", "712345678", "Nairobi", "2024-03-05", None),
        ("J. Kamau", "jkamau@yahoo.com", "+254722456789", "Nairobi", "18/03/2024", 8300),
        ("Mary Njeri", "mary.n@gmail.com", "0733567890", "Nakuru", "2024-04-02", 15200),
        ("Peter Otieno", "peter.otieno@hotmail.com", "0701678901", "Kisumu", "2024-04-21", 4100),
        # Different person, same phone
        ("Wilson Otieno", "wilson.otieno@gmail.com", "0701678901", "Kisumu", "2024-11-02", 3900),
        (None, None, None, None, None, None),
        ("Esther Akinyi", "esther.akinyi@gmail.com", "0113345678", "Kisumu", datetime(2024, 7, 24), 7100),
    ]


def write_sample(out):
    out = Path(out)
    wb = Workbook()
    ws = wb.active
    ws.title = "Customers"
    ws.append(["Customer Name", "Email", "Phone", "City", "Signup Date", "Total Spend (KES)"])
    for row in build_rows():
        ws.append(list(row))
    for col, width in zip("ABCDEF", (24, 32, 20, 12, 20, 18)):
        ws.column_dimensions[col].width = width
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def main():
    print(f"Wrote {write_sample(Path(__file__).parent / 'data' / 'messy_customers.xlsx')}")


if __name__ == "__main__":
    main()