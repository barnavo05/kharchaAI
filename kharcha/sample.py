"""Synthetic statement generator for KharchaAI demos.
Creates realistic fake transactions + an SBI-style PDF (safe to show on camera).
"""
import random
from datetime import datetime, timedelta
import pandas as pd

MERCHANTS = [
    # (narration template, category-ish, min, max, monthly_freq)
    ("UPI/ZOMATO/Zomato Ltd", 120, 520, 9),
    ("UPI/SWIGGY/Bundl Technologies", 110, 480, 7),
    ("UPI/BLINKIT/Blink Commerce", 150, 900, 6),
    ("UPI/AMAZON PAY/Amazon India", 300, 3500, 3),
    ("UPI/FLIPKART/Flipkart Internet", 400, 2800, 2),
    ("UPI/UBER/Uber India", 90, 420, 8),
    ("UPI/RAPIDO/Roppen Transport", 40, 180, 6),
    ("UPI/IRCTC/Indian Railways", 350, 1800, 1),
    ("POS/STARBUCKS COFFEE/Kolkata", 280, 650, 2),
    ("UPI/PHARMEASY/API Holdings", 150, 800, 1),
    ("UPI/BOOKMYSHOW/Big Tree Ent", 250, 900, 1),
    ("UPI/JIO RECHARGE/Reliance Jio", 239, 239, 1),
    ("BIL/NETFLIX.COM/Netflix Sub", 199, 199, 1),
    ("BIL/SPOTIFY/Spotify India", 119, 119, 1),
    ("UPI/CULTFIT/Curefit Health", 1100, 1100, 1),
    ("UPI/WBSEDCL/Electricity Bill", 800, 1600, 1),
    ("UPI/PAID TO RAHUL SHARMA/P2P Transfer", 200, 2000, 2),
    ("UPI/ZERODHA/SIP Investment", 2000, 2000, 1),
]


def make_transactions(months: int = 4, seed: int = 7) -> pd.DataFrame:
    random.seed(seed)
    end = datetime.now().replace(day=5)
    start = (end - timedelta(days=30 * months)).replace(day=1)
    rows, balance = [], 48_000.0
    d = start
    # salary credits on the 1st
    while d <= end:
        month_start = d.replace(day=1)
        rows.append((month_start, "NEFT/ACME ANALYTICS PVT LTD/SALARY", 0.0, 42_000.0))
        d = (month_start + timedelta(days=32)).replace(day=1)
    for narration, lo, hi, freq in MERCHANTS:
        d = start
        while d <= end:
            for _ in range(max(1, int(random.gauss(freq, freq * 0.25)))):
                day = min(28, max(1, int(random.uniform(1, 28))))
                # fixed-amount = subscription-like; keep exact amount monthly
                amt = float(lo) if lo == hi else round(random.uniform(lo, hi), 0)
                rows.append((d.replace(day=day), narration, amt, 0.0))
            d = (d.replace(day=1) + timedelta(days=32)).replace(day=1)
    rows.sort(key=lambda r: r[0])
    out = []
    for date, desc, debit, credit in rows:
        balance += credit - debit
        out.append(dict(date=date, description=desc, debit=debit,
                        credit=credit, balance=round(balance, 2)))
    return pd.DataFrame(out)


def make_sbi_pdf(path: str, df: pd.DataFrame | None = None):
    """Render transactions as a fake SBI-style statement PDF (via reportlab)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet

    df = df if df is not None else make_transactions()
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(path, pagesize=A4, topMargin=14 * mm, bottomMargin=12 * mm)
    story = [
        Paragraph("<b>STATE BANK OF INDIA</b> — Account Statement (SAMPLE / SYNTHETIC DATA)",
                  styles["Title"]),
        Paragraph("Account: XXXXXX1234 · Branch: DEMO BRANCH · This is fake data for demo purposes.",
                  styles["Normal"]),
        Spacer(1, 6 * mm),
    ]
    header = ["Txn Date", "Value Date", "Description", "Ref No.", "Debit", "Credit", "Balance"]
    data = [header]
    for r in df.itertuples():
        d = r.date.strftime("%d-%m-%Y")
        data.append([d, d, r.description[:46], f"REF{r.Index:06d}",
                     f"{r.debit:,.2f}" if r.debit else "",
                     f"{r.credit:,.2f}" if r.credit else "",
                     f"{r.balance:,.2f}"])
    t = Table(data, repeatRows=1,
              colWidths=[22 * mm, 22 * mm, 62 * mm, 24 * mm, 20 * mm, 20 * mm, 24 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a6b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 6.5),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5fa")]),
        ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
    ]))
    story.append(t)
    doc.build(story)
    return path
