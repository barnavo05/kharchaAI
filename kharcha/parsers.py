"""KharchaAI statement parsers: SBI PDF, PhonePe PDF, generic CSV."""
import io
import re
import pandas as pd
import pdfplumber
from dateutil import parser as dtparser

STANDARD_COLS = ["date", "description", "debit", "credit", "balance"]


def _num(x):
    """Parse Indian-formatted amounts like '1,23,456.78' -> float."""
    if x is None:
        return 0.0
    s = str(x).replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    s = s.replace("(", "-").replace(")", "")
    if s in ("", "-", "--", "NA"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _date(x):
    try:
        return dtparser.parse(str(x).strip(), dayfirst=True, fuzzy=True)
    except Exception:
        return None


# ---------------------------------------------------------------- SBI PDF ---
def parse_sbi_pdf(file_bytes: bytes) -> pd.DataFrame:
    """Parse an SBI account statement PDF (table layout:
    Txn Date | Value Date | Description | Ref No | Debit | Credit | Balance).
    """
    rows = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                for r in table:
                    if not r or len(r) < 5:
                        continue
                    cells = [(c or "").strip() for c in r]
                    d = _date(cells[0])
                    if d is None:  # header / junk row
                        continue
                    # Layouts: 7 cols (with value date + ref) or 5-6 cols
                    if len(cells) >= 7:
                        desc, debit, credit, bal = cells[2], cells[4], cells[5], cells[6]
                    elif len(cells) == 6:
                        desc, debit, credit, bal = cells[1], cells[3], cells[4], cells[5]
                    else:
                        desc, debit, credit, bal = cells[1], cells[2], cells[3], cells[4]
                    rows.append(
                        dict(date=d, description=re.sub(r"\s+", " ", desc),
                             debit=_num(debit), credit=_num(credit), balance=_num(bal))
                    )
    df = pd.DataFrame(rows, columns=STANDARD_COLS)
    if df.empty:
        raise ValueError("No transactions found — is this a text-based SBI statement PDF?")
    return df.sort_values("date").reset_index(drop=True)


# ------------------------------------------------------------ PhonePe PDF ---
_PP_DATE = re.compile(r"^(?:[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4}|\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4})")
_PP_AMT = re.compile(r"(DEBIT|CREDIT)\s*[^\d\n]{0,4}([\d,]+(?:\.\d{1,2})?)", re.I)
_PP_WHO = re.compile(r"(Paid to|Received from|Payment to|Transfer to|Transfer from)\s+(.+)", re.I)


def parse_phonepe_pdf(file_bytes: bytes) -> pd.DataFrame:
    """Parse a PhonePe transaction statement PDF (text layout with
    'Paid to X ... DEBIT ₹123' blocks)."""
    rows = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)

    current_date, current_who = None, None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if _PP_DATE.match(line):
            current_date = _date(_PP_DATE.match(line).group(0))
            rest = line[_PP_DATE.match(line).end():].strip()
            m = _PP_WHO.search(rest)
            if m:
                current_who = f"{m.group(1)} {m.group(2)}".strip()
        m = _PP_WHO.search(line)
        if m:
            current_who = f"{m.group(1)} {m.group(2)}".strip()
        m = _PP_AMT.search(line)
        if m and current_date is not None:
            kind, amt = m.group(1).upper(), _num(m.group(2))
            rows.append(
                dict(date=current_date,
                     description=re.sub(r"\s+", " ", current_who or "UPI Transaction"),
                     debit=amt if kind == "DEBIT" else 0.0,
                     credit=amt if kind == "CREDIT" else 0.0,
                     balance=0.0)
            )
            current_who = None
    df = pd.DataFrame(rows, columns=STANDARD_COLS)
    if df.empty:
        raise ValueError("No transactions found — is this a PhonePe statement PDF (text-based)?")
    return df.sort_values("date").reset_index(drop=True)


# ------------------------------------------------------------ CSV fallback --
def parse_csv(file_bytes: bytes) -> pd.DataFrame:
    """Generic CSV: needs date + description + (debit/credit) or signed amount."""
    df = pd.read_csv(io.BytesIO(file_bytes))
    df.columns = [c.strip().lower() for c in df.columns]
    col = {c: c for c in df.columns}
    date_c = next((c for c in df.columns if "date" in c), None)
    desc_c = next((c for c in df.columns if c in ("description", "narration", "details", "particulars", "merchant")), None)
    if date_c is None or desc_c is None:
        raise ValueError("CSV needs at least a date and a description/narration column.")
    out = pd.DataFrame()
    out["date"] = df[date_c].map(_date)
    out["description"] = df[desc_c].astype(str)
    if "debit" in col and "credit" in col:
        out["debit"], out["credit"] = df["debit"].map(_num), df["credit"].map(_num)
    elif "amount" in col:
        amt = df["amount"].map(_num)
        out["debit"] = amt.where(amt < 0, 0).abs()
        out["credit"] = amt.where(amt > 0, 0)
    else:
        raise ValueError("CSV needs debit/credit columns or a signed amount column.")
    out["balance"] = df["balance"].map(_num) if "balance" in col else 0.0
    out = out.dropna(subset=["date"])
    return out.sort_values("date").reset_index(drop=True)


PARSERS = {
    "SBI (PDF)": parse_sbi_pdf,
    "PhonePe (PDF)": parse_phonepe_pdf,
    "Generic CSV": parse_csv,
}
