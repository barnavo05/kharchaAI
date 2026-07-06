"""KharchaAI chat: demo-mode intent router + Gemini context-stuffing."""
import json
import re
import urllib.request
import pandas as pd

from .insights import fmt_inr, category_spend, top_merchants, detect_subscriptions, kpis
from .categorize import CATEGORIES

MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})


def _month_filter(df: pd.DataFrame, q: str) -> tuple[pd.DataFrame, str]:
    for name, num in MONTHS.items():
        if re.search(rf"\b{name}\b", q):
            sub = df[df["date"].dt.month == num]
            if not sub.empty:
                return sub, f" in {name.title()}"
    return df, ""


def answer_demo(df: pd.DataFrame, question: str) -> str:
    """Answer common money questions with pure Pandas. No API needed."""
    q = question.lower()
    scope, suffix = _month_filter(df, q)

    if re.search(r"subscri|recurring|forgot", q):
        subs = detect_subscriptions(df)
        if subs.empty:
            return "No recurring payments detected. Either you're disciplined or the data window is too short."
        lines = [f"- **{r.merchant}** ≈ {fmt_inr(r.amount)}/month (~{fmt_inr(r.yearly_cost)}/yr)"
                 for r in subs.itertuples()]
        return "Recurring payments detected:\n" + "\n".join(lines)

    # merchant / category spend
    for cat in CATEGORIES:
        if cat.lower() in q:
            amt = scope.loc[scope["category"] == cat, "debit"].sum()
            n = int((scope["category"] == cat).sum())
            return f"You spent **{fmt_inr(amt)}** on {cat}{suffix} across {n} transactions."
    for merchant in scope["merchant"].unique():
        if len(merchant) >= 4 and merchant.lower() in q:
            m = scope[scope["merchant"] == merchant]
            return (f"**{merchant}**{suffix}: {fmt_inr(m['debit'].sum())} spent over "
                    f"{len(m)} transactions (avg {fmt_inr(m['debit'].mean())}).")

    if re.search(r"biggest|largest|highest|max", q):
        row = scope.loc[scope["debit"].idxmax()]
        return (f"Biggest hit{suffix}: **{fmt_inr(row['debit'])}** to **{row['merchant']}** "
                f"on {row['date'].strftime('%d %b %Y')} ({row['category']}).")

    if re.search(r"where.*(money|paisa)|most.*spen|top categor|breakdown", q):
        cats = category_spend(scope).head(5)
        lines = [f"- {r.category}: {fmt_inr(r.spend)}" for r in cats.itertuples()]
        return f"Top spending categories{suffix}:\n" + "\n".join(lines)

    if re.search(r"top merchant|who did i pay|favourite|favorite", q):
        tm = top_merchants(scope, 5)
        lines = [f"- {r.merchant}: {fmt_inr(r.spend)} ({r.visits}x)" for r in tm.itertuples()]
        return f"Top merchants{suffix}:\n" + "\n".join(lines)

    if re.search(r"total|overall|kitna|how much did i spend", q):
        k = kpis(scope)
        return (f"Total spend{suffix}: **{fmt_inr(k['total_spend'])}** · income "
                f"{fmt_inr(k['total_income'])} · daily burn ≈ {fmt_inr(k['daily_burn'])}.")

    if re.search(r"save|saving", q):
        k = kpis(scope)
        verdict = "You saved money. Frame this statement." if k["net"] > 0 else "Net negative. The statement has spoken."
        return f"Net position{suffix}: **{fmt_inr(k['net'])}**. {verdict}"

    return ("Demo mode understands questions about categories, merchants, months, totals, "
            "subscriptions and biggest spends. Try: *'How much on Food Delivery in March?'* "
            "— or plug in a Gemini API key in the sidebar for full free-form answers.")


def answer_gemini(df: pd.DataFrame, question: str, api_key: str,
                  history: list[dict] | None = None) -> str:
    slim = df[["date", "merchant", "category", "debit", "credit"]].copy()
    slim["date"] = slim["date"].dt.strftime("%Y-%m-%d")
    context = slim.to_csv(index=False)
    system = (
        "You are KharchaAI, a sharp, slightly witty Indian personal-finance analyst. "
        "Answer using ONLY the transaction data below. Always give exact ₹ amounts "
        "(Indian number format) and mention which transactions support your answer. "
        "Keep answers short and punchy.\n\nTRANSACTIONS CSV:\n" + context
    )
    contents = []
    for h in (history or [])[-6:]:
        contents.append({"role": "user" if h["role"] == "user" else "model",
                         "parts": [{"text": h["content"]}]})
    contents.append({"role": "user", "parts": [{"text": question}]})
    body = json.dumps({
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
    }).encode()
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={api_key}",
        data=body, headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        return f"Gemini call failed ({e}). Falling back to demo mode:\n\n" + answer_demo(df, question)
