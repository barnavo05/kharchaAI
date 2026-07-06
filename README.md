# 🪙 KharchaAI

**Ask your bank statement anything. It will answer. With receipts.**

Upload an SBI or PhonePe statement PDF (or any CSV) → every transaction gets auto-categorized → interactive dashboard of your spending → chat with your money in plain English.

## ✨ Features

- **Multi-format parsing** — SBI PDF, PhonePe PDF, generic CSV
- **Auto-categorization** — 15 categories tuned for Indian merchants (Zomato, Blinkit, IRCTC, Jio…)
- **Subscription detective** — finds recurring fixed-amount charges you forgot about, with yearly cost
- **The Roast** — one brutal one-liner about your worst spending habit
- **Ask anything** — "How much on Food Delivery in March?" → exact rupees
- **Two brains** — works fully offline in demo mode (rule-based), or plug in a free Gemini API key for free-form AI answers
- **Privacy-first** — nothing stored, everything in-memory, gone when you close the tab

## 🚀 Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then hit **✨ Try with sample data** in the sidebar — no statement or API key needed.

## 🔑 Gemini mode (optional)

Get a free key at https://aistudio.google.com/apikey and paste it in the sidebar. Categorization and chat switch from rules to Gemini 2.0 Flash automatically.

## ☁️ Deploy free (Streamlit Cloud)

1. Push this folder to a public GitHub repo
2. Go to https://share.streamlit.io → New app → pick the repo → main file `app.py`
3. Done. Share the link.

## 🎬 Recording the demo

Use `sample_statement.pdf` (included — 100% synthetic data, safe on camera):

1. Upload it with format = **SBI (PDF)**
2. Let the roast + dashboard load (that's your hook shot)
3. Open **Ask KharchaAI** → click "What subscriptions am I forgetting?"
4. Type one custom question: "How much on Zomato in March?"

Total: ~35 seconds. Perfect reel length.

## 🏗️ Architecture

```
PDF/CSV → pdfplumber/pandas parser → normalized DataFrame
        → categorizer (regex rules | Gemini batch, cached)
        → insights engine (KPIs, trends, subscription detection)
        → Streamlit UI (dashboard + chat)
Chat: full categorized statement stuffed into Gemini context
      (deliberate choice over vector RAG — statements are small,
      context-stuffing is more accurate for tabular data)
```

## 📁 Structure

```
kharchaai/
├── app.py                  # Streamlit UI
├── kharcha/
│   ├── parsers.py          # SBI / PhonePe / CSV parsers
│   ├── categorize.py       # rules + Gemini categorization
│   ├── insights.py         # KPIs, subscriptions, roasts
│   ├── chat.py             # demo Q&A + Gemini chat
│   └── sample.py           # synthetic data + fake PDF generator
├── sample_statement.pdf    # synthetic demo statement
└── requirements.txt
```

Built by [Barnavo Dey](https://linkedin.com/in/barnavodey) · [GitHub](https://github.com/barnavo05)
