import os
import sqlite3
import pandas as pd
import streamlit as st
from google import genai
from generate_data import build_dummy_data

DB_PATH = "cell_admin_dummy.db"
CSV_PATH = "cell_admin_dummy.csv"

st.set_page_config(
    page_title="Cell Administrator AI Assistant",
    page_icon="⚡",
    layout="wide",
)

# Ensure dummy DB exists on first launch
if not os.path.exists(DB_PATH):
    build_dummy_data(DB_PATH, CSV_PATH)

SCHEMA_DESC = """
Table: cell_components
Columns:
- cell_id (TEXT, e.g. 'C-1001' to 'C-1100')
- parent_stack_id (TEXT, e.g. 'STK-01' to 'STK-10')
- component_type (TEXT: Anode Plate, Cathode Plate, Membrane, Bipolar Frame, Gasket Set, End Flange, Current Collector, Flow Field Mesh, Tie Rod Assembly, Seal Ring)
- component_serial_no (TEXT, unique per component)
- component_revision_ver (TEXT: 'Rev-1.0', 'Rev-1.1', 'Rev-2.0')
- supplier_lot_batch_id (TEXT: 'LOT-2026-A', 'LOT-2026-B', 'LOT-2026-C', 'LOT-2026-D')
- assembly_date (TEXT, YYYY-MM-DD)
- operator_id (TEXT: 'OP-101' to 'OP-105')
- torque_test_status (TEXT: 'Pass', 'Fail', 'Pending')
- leak_test_result (TEXT: 'Pass', 'Fail', 'Pending')
- qa_signoff_date (TEXT, YYYY-MM-DD or NULL)
- lifecycle_status (TEXT: 'Active', 'In Refurbishment', 'New', 'Quarantined')
- refurbishment_count (INTEGER: 0 to 3)
- last_refurbished_date (TEXT, YYYY-MM-DD or NULL)
- failure_mode_code (TEXT: 'None', 'Gasket Wear', 'Micro-Leak', 'Voltage Drift', 'Torque Loss')
- warranty_expiry_date (TEXT, YYYY-MM-DD)
- record_verified_flag (INTEGER: 1 = Verified, 0 = Incomplete/Failed)
"""

@st.cache_data
def get_kpis():
    with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as conn:
        total_cells = conn.execute("SELECT COUNT(DISTINCT cell_id) FROM cell_components").fetchone()[0]
        total_comps = conn.execute("SELECT COUNT(*) FROM cell_components").fetchone()[0]
        verified_comps = conn.execute("SELECT COUNT(*) FROM cell_components WHERE record_verified_flag = 1").fetchone()[0]
        qa_issues = conn.execute(
            "SELECT COUNT(*) FROM cell_components WHERE leak_test_result != 'Pass' OR torque_test_status != 'Pass'"
        ).fetchone()[0]
    return total_cells, total_comps, verified_comps, qa_issues

def generate_sql(question: str) -> str:
    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    prompt = f"""You are a read-only SQLite expert for the Cell Administrator industrial database.
Use ONLY this table and schema:
{SCHEMA_DESC}

Return ONLY a valid SQLite SELECT query that answers: "{question}"
Rules:
- Use only SELECT (no INSERT, UPDATE, DELETE, DROP, ALTER).
- Do NOT wrap in markdown code fences or backticks.
- Limit results to 100 rows unless asked for aggregations.
"""
    resp = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    sql = resp.text.strip().replace("```sql", "").replace("```", "").strip()
    return sql

def run_readonly_sql(sql: str):
    if not sql.upper().startswith("SELECT"):
        raise ValueError("Blocked for safety: Only read-only SELECT queries are permitted.")
    with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as conn:
        return pd.read_sql_query(sql, conn)

# --- HEADER & KPIs ---
st.title("⚡ Cell Administrator — AI Traceability Assistant")
st.caption("Read-only natural-language query demo over 100 synthetic green hydrogen cells (1,000 serialized components). Designed for offline/on-premise deployment.")

total_cells, total_comps, verified_comps, qa_issues = get_kpis()
k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Cells", total_cells)
k2.metric("Serialized Components", f"{total_comps:,}")
k3.metric("Verified QA Records", f"{verified_comps:,}", f"{round(verified_comps / total_comps * 100, 1)}%")
k4.metric("Open QA Issues / Pending", qa_issues)

st.divider()

tab_chat, tab_data = st.tabs(["💬 AI Query Assistant", "📊 Raw Data Explorer"])

with tab_chat:
    st.markdown("**Quick Demo Questions (click any to run):**")
    quick_questions = [
        "List all 10 components and serial numbers for cell C-1042.",
        "Which active cells contain components from supplier lot LOT-2026-B?",
        "Show all components where leak_test_result is Fail or Pending.",
        "How many cells per stack have been refurbished more than once?",
        "Count QA failures grouped by failure_mode_code.",
        "Which operator assembled the most components with verified QA?",
    ]

    selected_q = None
    cols = st.columns(2)
    for i, q in enumerate(quick_questions):
        if cols[i % 2].button(q, use_container_width=True):
            selected_q = q

    user_q = st.chat_input("Ask a question about cells, serial numbers, batches, or QA checks...") or selected_q

    if user_q:
        st.markdown(f"### 🔎 Question: *{user_q}*")
        with st.spinner("Translating to read-only SQL and querying database..."):
            try:
                sql_query = generate_sql(user_q)
                df_result = run_readonly_sql(sql_query)

                with st.expander("View Generated Read-Only SQL Query", expanded=True):
                    st.code(sql_query, language="sql")

                st.success(f"Returned **{len(df_result)}** row(s) directly from the database (zero hallucination).")
                st.dataframe(df_result, use_container_width=True)
            except Exception as e:
                st.error(f"Could not execute query: {e}")

with tab_data:
    st.subheader("Full Synthetic Dataset (100 Cells × 10 Components)")
    df_all = run_readonly_sql("SELECT * FROM cell_components")
    col_f1, col_f2 = st.columns(2)
    stack_filter = col_f1.multiselect("Filter by Stack ID", sorted(df_all["parent_stack_id"].unique()))
    status_filter = col_f2.multiselect("Filter by Lifecycle Status", sorted(df_all["lifecycle_status"].unique()))

    filtered = df_all.copy()
    if stack_filter:
        filtered = filtered[filtered["parent_stack_id"].isin(stack_filter)]
    if status_filter:
        filtered = filtered[filtered["lifecycle_status"].isin(status_filter)]

    st.dataframe(filtered, use_container_width=True, height=400)
    st.download_button(
        "Download CSV Dataset",
        data=filtered.to_csv(index=False).encode("utf-8"),
        file_name="cell_admin_dummy.csv",
        mime="text/csv",
    )
