import streamlit as st
import pandas as pd
import numpy as np
import re
import io
from datetime import datetime

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Data Quality Auditor",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Professional Slate Theme ──────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

:root {
    --bg-main: #0f172a;
    --bg-card: #1e293b;
    --accent: #38bdf8;
    --text-main: #f1f5f9;
    --text-dim: #94a3b8;
    --border: #334155;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background-color: var(--bg-main);
    color: var(--text-main);
}

.app-header {
    background: var(--bg-card);
    border-bottom: 3px solid var(--accent);
    border-radius: 12px;
    padding: 1.5rem 2rem;
    margin-bottom: 2rem;
    display: flex;
    align-items: center;
    gap: 1.5rem;
}
.app-header h1 {
    font-size: 1.8rem;
    font-weight: 700;
    margin: 0;
}

.metric-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 1rem;
    margin-bottom: 2rem;
}
.metric-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 1.2rem;
    text-align: center;
}
.metric-card .val {
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.8rem;
    font-weight: 700;
    color: var(--accent);
}

.stButton > button, .stDownloadButton > button {
    background: var(--bg-card) !important;
    color: var(--text-main) !important;
    border: 1px solid var(--accent) !important;
    border-radius: 8px !important;
    width: 100%;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    background: var(--accent) !important;
    color: var(--bg-main) !important;
}
</style>
""", unsafe_allow_html=True)

# ── Validation Patterns ───────────────────────────────────────────────────────
EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
PHONE_RE = re.compile(r'^[\+\-\s\.\(\)0-9]{7,20}$')

# ── Logic ───────────────────────────────────────────────────────────────────

def detect_column_type(series: pd.Series) -> str:
    s = series.dropna().astype(str).str.strip()
    if s.empty: return "unknown"
    sample = s.head(100)
    
    # Check for emails
    if sample.apply(lambda x: bool(EMAIL_RE.match(x))).mean() > 0.4: return "email"
    # Check for phones (must contain digits but may have formatting)
    if sample.apply(lambda x: bool(PHONE_RE.match(x)) and any(char.isdigit() for char in x)).mean() > 0.4: return "phone"
    # Check for numeric
    if pd.to_numeric(sample, errors='coerce').notna().mean() > 0.8: return "numeric"
    
    return "string"

def audit_dataset(df: pd.DataFrame):
    df_audited = df.copy()
    row_errors = [[] for _ in range(len(df))]
    summary_list = []

    for col in df.columns:
        series = df[col]
        ctype = detect_column_type(series)
        null_count = series.isna().sum()
        
        # 1. Missing Values
        if null_count > 0:
            for idx in df.index[series.isna()]:
                row_errors[idx].append(f"[{col}] missing")

        s_notna = series.dropna().astype(str).str.strip()
        
        # 2. Email Validation
        if ctype == "email":
            invalid_email = s_notna.apply(lambda x: not bool(EMAIL_RE.match(x)))
            for idx in s_notna.index[invalid_email]:
                row_errors[idx].append(f"[{col}] invalid email format")
        
        # 3. Phone Validation
        elif ctype == "phone":
            invalid_phone = s_notna.apply(lambda x: not bool(PHONE_RE.match(x)))
            for idx in s_notna.index[invalid_phone]:
                row_errors[idx].append(f"[{col}] invalid phone format")

        # 4. Numeric Validation (Mixed types)
        elif ctype == "numeric":
            mixed = pd.to_numeric(series, errors='coerce').isna() & series.notna()
            for idx in df.index[mixed]:
                row_errors[idx].append(f"[{col}] non-numeric value")

        summary_list.append({
            "Column": col,
            "Detected Type": ctype,
            "Nulls": null_count,
            "Completeness": f"{round((1 - null_count/len(df))*100, 1)}%",
            "Unique": series.nunique()
        })

    # Global Duplicates
    dupes = df.duplicated(keep=False)
    for idx in df.index[dupes]:
        row_errors[idx].append("Duplicate record")

    df_audited["Issues Found"] = [", ".join(list(dict.fromkeys(e))) if e else "Clean" for e in row_errors]
    return df_audited, pd.DataFrame(summary_list)

def get_excel_report(df_audited, df_summary):
    output = io.BytesIO()
    # Ensure xlsxwriter is installed!
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df_audited.to_excel(writer, index=False, sheet_name='Cleaned Data')
        df_summary.to_excel(writer, index=False, sheet_name='Column Summary')
    return output.getvalue()

# ── App UI ────────────────────────────────────────────────────────────────────

st.markdown("""
<div class="app-header">
  <div style="font-size:2.5rem">🛡️</div>
  <div>
    <h1>Data Quality Auditor</h1>
    <p>Upload files · Automated email & phone validation · Professional Reports</p>
  </div>
</div>
""", unsafe_allow_html=True)

uploaded = st.file_uploader("Upload CSV or Excel file", type=["csv", "xlsx"])

if not uploaded:
    st.info("Please upload a file to begin.")
    st.stop()

# Process
df = pd.read_csv(uploaded) if uploaded.name.endswith('.csv') else pd.read_excel(uploaded)
df_audited, summary_df = audit_dataset(df)

# Stats
issue_rows = df_audited[df_audited["Issues Found"] != "Clean"].shape[0]
st.markdown(f"""
<div class="metric-grid">
    <div class="metric-card"><div class="val">{len(df):,}</div><div class="lbl">Total Rows</div></div>
    <div class="metric-card"><div class="val" style="color:#f87171">{issue_rows:,}</div><div class="lbl">Rows with Issues</div></div>
    <div class="metric-card"><div class="val" style="color:#34d399">{round((1 - issue_rows/len(df))*100, 1)}%</div><div class="lbl">Health Score</div></div>
</div>
""", unsafe_allow_html=True)

# Tabs
t1, t2, t3 = st.tabs(["🔍 Audit", "📊 Summary", "📥 Export"])
with t1: st.dataframe(df_audited, use_container_width=True)
with t2: st.table(summary_df)
with t3:
    st.download_button(
        label="🚀 Download Detailed Audit (.xlsx)",
        data=get_excel_report(df_audited, summary_df),
        file_name=f"audit_{datetime.now().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )