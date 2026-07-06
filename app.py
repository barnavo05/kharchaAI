"""KharchaAI — Ask your bank statement anything. Streamlit app."""
import io
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from kharcha.parsers import PARSERS
from kharcha.categorize import apply_categories
from kharcha.insights import (fmt_inr, kpis, category_spend, top_merchants,
                              monthly_trend, detect_subscriptions, roast_line)
from kharcha.chat import answer_demo, answer_gemini
from kharcha.sample import make_transactions

# ----------------------------------------------------------------- theming --
INK = "#0D1017"; SURFACE = "#151B27"; SURFACE2 = "#1C2434"
MARIGOLD = "#FFB454"; MINT = "#4ADE80"; CORAL = "#F87171"
TEXT = "#E8ECF4"; MUTED = "#8B95A8"
PALETTE = ["#FFB454", "#4ADE80", "#7DD3FC", "#F87171", "#C4B5FD",
           "#FCD34D", "#6EE7B7", "#FDA4AF", "#93C5FD", "#FDBA74"]

st.set_page_config(page_title="KharchaAI", page_icon="🪙", layout="wide")

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@600;700;800&family=Inter:wght@400;500;600&display=swap');
html, body, [class*="css"] {{ font-family: 'Inter', sans-serif; }}
.stApp {{ background: radial-gradient(1200px 500px at 80% -10%, #1a2438 0%, {INK} 55%); color: {TEXT}; }}
h1, h2, h3 {{ font-family: 'Sora', sans-serif !important; letter-spacing: -0.02em; }}
section[data-testid="stSidebar"] {{ background: {SURFACE}; border-right: 1px solid #232D40; }}
.kh-hero {{ padding: 8px 0 2px 0; }}
.kh-brand {{ font-family:'Sora'; font-weight:800; font-size:2.6rem; color:{TEXT}; }}
.kh-brand span {{ color:{MARIGOLD}; }}
.kh-tag {{ color:{MUTED}; font-size:1.02rem; margin-top:-6px; }}
.kh-roast {{ background:linear-gradient(90deg, rgba(255,180,84,.12), rgba(255,180,84,.03));
  border:1px solid rgba(255,180,84,.35); border-radius:14px; padding:14px 18px;
  font-size:1.05rem; color:{TEXT}; margin:10px 0 4px 0; }}
.kh-roast b {{ color:{MARIGOLD}; }}
.kh-card {{ background:{SURFACE}; border:1px solid #232D40; border-radius:16px; padding:18px 20px; }}
.kh-kpi-label {{ color:{MUTED}; font-size:.8rem; text-transform:uppercase; letter-spacing:.08em; }}
.kh-kpi-value {{ font-family:'Sora'; font-weight:700; font-size:1.7rem; margin-top:2px;
  font-variant-numeric: tabular-nums; }}
.kh-pos {{ color:{MINT}; }} .kh-neg {{ color:{CORAL}; }} .kh-gold {{ color:{MARIGOLD}; }}
.kh-privacy {{ color:{MUTED}; font-size:.8rem; border-top:1px solid #232D40; padding-top:10px; }}
div[data-testid="stMetric"] {{ background:{SURFACE}; border:1px solid #232D40;
  border-radius:14px; padding:12px 16px; }}
button[kind="primary"] {{ background:{MARIGOLD} !important; color:#1a1200 !important; }}
</style>
""", unsafe_allow_html=True)


def chart_layout(fig, h=340):
    fig.update_layout(
        height=h, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT, family="Inter"), margin=dict(l=10, r=10, t=30, b=10),
        colorway=PALETTE, legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(gridcolor="#232D40", zeroline=False)
    fig.update_yaxes(gridcolor="#232D40", zeroline=False)
    return fig


# ----------------------------------------------------------------- sidebar --
with st.sidebar:
    st.markdown("### 🪙 Load a statement")
    fmt = st.selectbox("Statement format", list(PARSERS.keys()))
    up = st.file_uploader("Upload statement", type=["pdf", "csv"],
                          help="PDF for SBI/PhonePe, CSV for anything else")
    use_sample = st.button("✨ Try with sample data", use_container_width=True)
    st.markdown("---")
    st.markdown("### 🔑 Gemini (optional)")
    api_key = st.text_input("API key", type="password",
                            help="Leave blank for demo mode — rule-based AI, zero setup")
    mode = "**Gemini mode** — free-form answers" if api_key else "**Demo mode** — no key needed"
    st.caption(mode)
    st.markdown('<div class="kh-privacy">🔒 Nothing is stored. Your statement lives in memory '
                'for this session only and vanishes when you close the tab.</div>',
                unsafe_allow_html=True)

if "cache" not in st.session_state:
    st.session_state.cache = {}
if "chat" not in st.session_state:
    st.session_state.chat = []

df = None
if use_sample:
    st.session_state.df_raw = make_transactions()
    st.session_state.chat = []
if up is not None:
    try:
        parser = PARSERS[fmt] if up.name.lower().endswith(".pdf") else PARSERS["Generic CSV"]
        st.session_state.df_raw = parser(up.read())
        st.session_state.chat = []
    except Exception as e:
        st.error(f"Couldn't parse that file: {e}")

# -------------------------------------------------------------------- hero --
st.markdown('<div class="kh-hero"><div class="kh-brand">Kharcha<span>AI</span></div>'
            '<div class="kh-tag">Ask your bank statement anything. It will answer. '
            'With receipts.</div></div>', unsafe_allow_html=True)

if "df_raw" not in st.session_state:
    st.markdown("")
    c1, c2, c3 = st.columns(3)
    for c, (icon, title, body) in zip((c1, c2, c3), [
        ("📄", "Drop a statement", "SBI or PhonePe PDF, or any CSV. Parsed in seconds."),
        ("🧠", "Auto-categorized", "Every transaction sorted — Zomato to rent to that gym you forgot."),
        ("💬", "Then just ask", "\u201cHow much on food delivery in March?\u201d Exact answers, exact rupees."),
    ]):
        c.markdown(f'<div class="kh-card"><h3>{icon} {title}</h3>'
                   f'<p style="color:{MUTED}">{body}</p></div>', unsafe_allow_html=True)
    st.info("👈 Upload a statement or hit **Try with sample data** to see it live.")
    st.stop()

with st.spinner("Categorizing transactions…"):
    df = apply_categories(st.session_state.df_raw, api_key or None, st.session_state.cache)

k = kpis(df)
st.markdown(f'<div class="kh-roast">🔥 <b>{roast_line(df)}</b></div>', unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
for c, label, value, cls in [
    (c1, "Total spend", fmt_inr(k["total_spend"]), "kh-neg"),
    (c2, "Total income", fmt_inr(k["total_income"]), "kh-pos"),
    (c3, "Net position", fmt_inr(k["net"]), "kh-pos" if k["net"] >= 0 else "kh-neg"),
    (c4, "Daily burn rate", fmt_inr(k["daily_burn"]), "kh-gold"),
]:
    c.markdown(f'<div class="kh-card"><div class="kh-kpi-label">{label}</div>'
               f'<div class="kh-kpi-value {cls}">{value}</div></div>', unsafe_allow_html=True)

st.markdown("")
tab1, tab2, tab3 = st.tabs(["📊 Dashboard", "🔁 Subscriptions", "💬 Ask KharchaAI"])

# --------------------------------------------------------------- dashboard --
with tab1:
    l, r = st.columns([3, 2])
    with l:
        mt = monthly_trend(df)
        fig = go.Figure()
        fig.add_bar(x=mt["month"], y=mt["spend"], name="Spend", marker_color=CORAL)
        fig.add_bar(x=mt["month"], y=mt["income"], name="Income", marker_color=MINT)
        fig.update_layout(barmode="group", title="Monthly spend vs income")
        st.plotly_chart(chart_layout(fig), use_container_width=True)
    with r:
        cs = category_spend(df)
        fig = px.pie(cs, values="spend", names="category", hole=0.62,
                     title="Where the money went")
        fig.update_traces(textinfo="percent", textfont_size=11)
        st.plotly_chart(chart_layout(fig), use_container_width=True)

    tm = top_merchants(df)
    fig = px.bar(tm.sort_values("spend"), x="spend", y="merchant", orientation="h",
                 title="Top merchants", text=tm.sort_values("spend")["spend"].map(fmt_inr))
    fig.update_traces(marker_color=MARIGOLD, textposition="outside", cliponaxis=False)
    st.plotly_chart(chart_layout(fig, 380), use_container_width=True)

    if k["biggest"] is not None:
        b = k["biggest"]
        st.caption(f"💥 Biggest single hit: {fmt_inr(b['debit'])} → {b['merchant']} "
                   f"on {b['date'].strftime('%d %b %Y')}")
    with st.expander("🧾 All transactions"):
        show = df[["date", "merchant", "category", "debit", "credit"]].copy()
        show["date"] = show["date"].dt.strftime("%d %b %Y")
        st.dataframe(show, use_container_width=True, height=380)

# ----------------------------------------------------------- subscriptions --
with tab2:
    subs = detect_subscriptions(df)
    if subs.empty:
        st.success("No recurring payments detected. Either impressive discipline or a short data window.")
    else:
        yearly = subs["yearly_cost"].sum()
        st.markdown(f'<div class="kh-roast">🔁 <b>{len(subs)} recurring payments</b> quietly '
                    f'eating <b>{fmt_inr(yearly)}/year</b>. You knew about all of them, right?</div>',
                    unsafe_allow_html=True)
        for r in subs.itertuples():
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.markdown(f"**{r.merchant}**  \n<span style='color:{MUTED}'>{r.category} · "
                        f"seen in {r.months} months</span>", unsafe_allow_html=True)
            c2.markdown(f"<div class='kh-kpi-value kh-gold' style='font-size:1.1rem'>"
                        f"{fmt_inr(r.amount)}/mo</div>", unsafe_allow_html=True)
            c3.markdown(f"<div style='color:{CORAL};font-weight:600'>{fmt_inr(r.yearly_cost)}/yr</div>",
                        unsafe_allow_html=True)
            st.markdown("<hr style='border-color:#232D40;margin:6px 0'>", unsafe_allow_html=True)

# --------------------------------------------------------------------- chat --
with tab3:
    presets = ["Where did most of my money go?", "How much on Food Delivery?",
               "What subscriptions am I forgetting?", "What was my biggest expense?"]
    cols = st.columns(len(presets))
    clicked = None
    for c, p in zip(cols, presets):
        if c.button(p, use_container_width=True):
            clicked = p

    for m in st.session_state.chat:
        with st.chat_message(m["role"], avatar="🪙" if m["role"] == "assistant" else "🙂"):
            st.markdown(m["content"])

    q = st.chat_input("Ask anything about your spending…") or clicked
    if q:
        st.session_state.chat.append({"role": "user", "content": q})
        with st.chat_message("user", avatar="🙂"):
            st.markdown(q)
        with st.chat_message("assistant", avatar="🪙"):
            with st.spinner("Reading your receipts…"):
                ans = (answer_gemini(df, q, api_key, st.session_state.chat)
                       if api_key else answer_demo(df, q))
            st.markdown(ans)
        st.session_state.chat.append({"role": "assistant", "content": ans})
