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
)

# ── Light & Minimalist Theme ──────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono&display=swap');

.stApp {
    background-color: #F8FAFC;
    color: #1E293B;
}

.app-header {
    background: white;
    padding: 2rem;
    border-radius: 16px;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
    margin-bottom: 2rem;
    border: 1px solid #E2E8F0;
}

.metric-card {
    background: white;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 1.5rem;
    text-align: center;
}

.stButton > button, .stDownloadButton > button {
    background-color: #2563EB !important;
    color: white !important;
    border-radius: 8px !important;
    width: 100%;
}
</style>
""", unsafe_allow_html=True)

# ── Improved Regex Patterns ──────────────────────────────────────────────────
# Tightened to ensure characters exist AFTER the @ and a dot exists with a TLD
EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
PHONE_RE = re.compile(r'^[\+\-\s\.\(\)0-9]{7,20}$')

# ── Logic ───────────────────────────────────────────────────────────────────

def detect_column_type(series: pd.Series) -> str:
    s = series.dropna().astype(str).str.strip()
    if s.empty: return "unknown"
    sample = s.head(100)
    
    # If many cells contain '@', it's an email column
    if sample.str.contains('@').mean() > 0.4: return "email"
    if sample.apply(lambda x: bool(PHONE_RE.match(x)) and any(c.isdigit() for c in x)).mean() > 0.4: return "phone"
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
                row_errors[idx].append(f"MISSING: {col}")

        s_clean = series.dropna().astype(str).str.strip()
        
        # 2. Strict Email Validation
        if ctype == "email":
            # This captures 'test@', 'admin@com', or 'joe@gmail'
            invalid = s_clean.apply(lambda x: not bool(EMAIL_RE.match(x)))
            for idx in s_clean.index[invalid]:
                row_errors[idx].append(f"BAD EMAIL: {col}")
        
        # 3. Phone Validation
        elif ctype == "phone":
            invalid = s_clean.apply(lambda x: not bool(PHONE_RE.match(x)))
            for idx in s_clean.index[invalid]:
                row_errors[idx].append(f"BAD PHONE: {col}")

        # 4. Numeric Validation
        elif ctype == "numeric":
            mixed = pd.to_numeric(series, errors='coerce').isna() & series.notna()
            for idx in df.index[mixed]:
                row_errors[idx].append(f"NOT NUMERIC: {col}")

        summary_list.append({
            "Field": col,
            "Type": ctype.upper(),
            "Empty": null_count,
            "Quality": f"{round((1 - null_count/len(df))*100, 1)}%"
        })

    # Duplicates
    dupes = df.duplicated(keep=False)
    for idx in df.index[dupes]:
        row_errors[idx].append("DUPLICATE")

    df_audited["Audit Log"] = [", ".join(list(dict.fromkeys(e))) if e else "✅ Clean" for e in row_errors]
    return df_audited, pd.DataFrame(summary_list)

# ── App UI ────────────────────────────────────────────────────────────────────

st.markdown("""
<div class="app-header">
    <h1>🛡️ Data Quality Auditor</h1>
</div>
""", unsafe_allow_html=True)

uploaded = st.file_uploader("", type=["csv", "xlsx"])

if uploaded:
    df = pd.read_csv(uploaded) if uploaded.name.endswith('.csv') else pd.read_excel(uploaded)
    df_audited, summary_df = audit_dataset(df)
    
    issue_rows = df_audited[df_audited["Audit Log"] != "✅ Clean"].shape[0]
    
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Records", len(df))
    col2.metric("Issue Rows", issue_rows, delta=-issue_rows, delta_color="inverse")
    col3.metric("Health Score", f"{round(((len(df)-issue_rows)/len(df))*100,1)}%")

    t1, t2, t3 = st.tabs(["🔍 Audit", "📊 Summary", "📥 Export"])

    with t1:
        # Highlighting logic: Rows with issues get a soft red tint
        def highlight_errors(row):
            return ['background-color: #fee2e2' if row['Audit Log'] != "✅ Clean" else '' for _ in row]

        st.dataframe(
            df_audited.style.apply(highlight_errors, axis=1), 
            use_container_width=True
        )

    with t2:
        st.table(summary_df)

    with t3:
        # Buffer for Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df_audited.to_excel(writer, index=False, sheet_name='Audit')
            summary_df.to_excel(writer, index=False, sheet_name='Summary')
        
        st.download_button(
            "Download Report (.xlsx)",
            data=output.getvalue(),
            file_name="data_audit.xlsx"
        )