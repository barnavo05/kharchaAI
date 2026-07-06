"""KharchaAI insights: KPIs, recurring-payment detection, roast lines."""
import pandas as pd


def fmt_inr(x: float) -> str:
    """Indian-style grouping: 1,23,456."""
    x = round(float(x))
    s, neg = str(abs(x)), x < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-₹" if neg else "₹") + s


def kpis(df: pd.DataFrame) -> dict:
    spend = df.loc[df["category"] != "Transfers", "debit"].sum()
    income = df["credit"].sum()
    days = max((df["date"].max() - df["date"].min()).days, 1)
    biggest = df.loc[df["debit"].idxmax()] if df["debit"].max() > 0 else None
    return dict(
        total_spend=spend,
        total_income=income,
        net=income - df["debit"].sum(),
        daily_burn=spend / days,
        n_txns=len(df),
        days=days,
        biggest=biggest,
    )


def category_spend(df: pd.DataFrame) -> pd.DataFrame:
    g = (df[(df["debit"] > 0) & (~df["category"].isin(["Transfers", "Investments"]))]
         .groupby("category")["debit"].sum()
         .sort_values(ascending=False).reset_index())
    return g.rename(columns={"debit": "spend"})


def top_merchants(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    g = (df[df["debit"] > 0].groupby("merchant")
         .agg(spend=("debit", "sum"), visits=("debit", "count"))
         .sort_values("spend", ascending=False).head(n).reset_index())
    return g


def monthly_trend(df: pd.DataFrame) -> pd.DataFrame:
    t = df.copy()
    t["month"] = t["date"].dt.to_period("M").dt.to_timestamp()
    g = t.groupby("month").agg(spend=("debit", "sum"), income=("credit", "sum")).reset_index()
    return g


def detect_subscriptions(df: pd.DataFrame) -> pd.DataFrame:
    """Recurring debits: same merchant, similar amount, seen in 2+ months."""
    t = df[df["debit"] > 0].copy()
    t["month"] = t["date"].dt.to_period("M")
    rows = []
    for merchant, grp in t.groupby("merchant"):
        if grp["month"].nunique() < 2 or len(grp) < 2:
            continue
        med = grp["debit"].median()
        if med <= 0:
            continue
        close = grp[(grp["debit"] - med).abs() / med <= 0.02]
        # true subscription: near-identical amount, ~once per month
        if close["month"].nunique() >= 3 and len(close) <= close["month"].nunique() + 1:
            rows.append(dict(
                merchant=merchant,
                amount=med,
                months=int(close["month"].nunique()),
                yearly_cost=med * 12,
                category=grp["category"].mode().iat[0],
            ))
    out = pd.DataFrame(rows)
    return out.sort_values("amount", ascending=False).reset_index(drop=True) if not out.empty else out


ROASTS = {
    "Food Delivery": "The delivery guy probably knows your dog's name by now.",
    "Dining Out": "Cooking at home remains an unexplored technology.",
    "Shopping": "The cart said add, and you obeyed. Every time.",
    "Subscriptions": "Paying monthly for things you forgot exist. Bold strategy.",
    "Entertainment": "At least the popcorn was… actually no, that was extra too.",
    "Transport": "You've basically funded someone's Ola incentive bonus.",
    "Groceries": "Respect. This is the responsible one. Mostly.",
    "Travel": "Wanderlust: 1, Bank balance: 0.",
    "Bills & Utilities": "Adulting tax. Unavoidable, unglamorous.",
    "Transfers": "Money moved around like a shell game.",
    "Other": "Mystery spends. Even the AI is confused.",
}


def roast_line(df: pd.DataFrame) -> str:
    cats = category_spend(df)
    if cats.empty:
        return "Statement looks suspiciously clean. Respect… or hidden cash economy?"
    top = cats.iloc[0]
    quip = ROASTS.get(top["category"], "Impressive commitment to spending.")
    return f"{fmt_inr(top['spend'])} on {top['category']}. {quip}"
