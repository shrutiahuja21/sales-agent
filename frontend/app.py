import streamlit as st
import requests
import pandas as pd
import altair as alt

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Agentic Sales Prototype", layout="wide")
st.title("🤖 Agentic Sales Prototype Dashboard")

page = st.sidebar.radio("Navigation", ["New Trigger", "Approval Queue", "CRM Logs", "Analytics"])

if page == "New Trigger":
    st.subheader("Submit New Sales Trigger")
    with st.form("trigger_form"):
        account_id = st.text_input("Account ID", "acct_1")
        account_name = st.text_input("Account Name", "Acme Inc")
        contact_email = st.text_input("Contact Email", "buyer@example.com")
        contact_name = st.text_input("Contact Name", "Pat Buyer")
        trigger_type = st.selectbox("Trigger Type", ["rfp", "hiring", "tech_stack_change"])
        trigger_detail = st.text_area("Trigger Detail", "migration project")
        estimated_value_usd = st.number_input("Estimated Value (USD)", 5000, 100000, 25000, step=1000)
        submit = st.form_submit_button("Submit")
    if submit:
        with st.spinner("Submitting..."):
            payload = {
                "account_id": account_id,
                "account_name": account_name,
                "contact_email": contact_email,
                "contact_name": contact_name,
                "trigger_type": trigger_type,
                "trigger_detail": trigger_detail,
                "estimated_value_usd": estimated_value_usd,
            }
            try:
                resp = requests.post(f"{API_URL}/trigger", json=payload, timeout=10)
                st.json(resp.json())
            except Exception as e:
                st.error(f"Error submitting trigger: {e}")

elif page == "Approval Queue":
    st.subheader("Pending Approvals")
    try:
        resp = requests.get(f"{API_URL}/approval/queue", timeout=5)
        queue = resp.json()
    except Exception as e:
        st.error(f"API not reachable: {e}")
        queue = {}
    if not queue:
        st.info("✅ No items in approval queue.")
    else:
        for account_id, item in queue.items():
            with st.expander(f"{item['trigger']['account_name']} ({account_id})"):
                st.write("**Trigger Detail:**", item['trigger']['trigger_detail'])
                st.write("**Bid Summary:**", item['plan']['bid_summary'])
                st.write("**Draft Email:**", item['plan']['email_draft'])
                if st.button(f"Approve {account_id}"):
                    try:
                        approve_resp = requests.post(f"{API_URL}/approval/approve/{account_id}", timeout=5)
                        st.success(approve_resp.json())
                    except Exception as e:
                        st.error(f"Approval failed: {e}")

elif page == "CRM Logs":
    st.subheader("CRM Activity Log")
    try:
        resp = requests.get(f"{API_URL}/crm/logs", timeout=5)
        logs = resp.json()
    except:
        logs = []
    if not logs:
        st.info("No logs yet.")
    else:
        df = pd.DataFrame(logs)
        st.dataframe(df, use_container_width=True)

elif page == "Analytics":
    st.subheader("📊 Outreach Analytics")
    try:
        resp = requests.get(f"{API_URL}/crm/logs", timeout=5)
        logs = resp.json()
    except:
        logs = []
    if not logs:
        st.warning("Not enough data yet.")
    else:
        df = pd.DataFrame(logs)
        total_triggers = df["action"].eq("trigger_received").sum()
        total_outreach = df["action"].eq("outreach_sent").sum()
        total_approvals = df["action"].eq("outreach_approved").sum()
        conversion_rate = round((total_outreach / total_triggers) * 100, 1) if total_triggers else 0
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Triggers", total_triggers)
        c2.metric("Approved Outreach", total_approvals)
        c3.metric("Outreach Sent", total_outreach)
        c4.metric("Conversion Rate", f"{conversion_rate}%")
        channel_df = df[df["action"] == "outreach_sent"]["channel"].value_counts().reset_index()
        channel_df.columns = ["channel", "count"]
        if not channel_df.empty:
            st.markdown("### Outreach by Channel")
            chart = alt.Chart(channel_df).mark_bar().encode(x="channel", y="count", tooltip=["channel", "count"])
            st.altair_chart(chart, use_container_width=True)
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            timeline_df = df.groupby(df["timestamp"].dt.date)["action"].count().reset_index()
            timeline_df.columns = ["date", "activity_count"]
            st.markdown("### Activity Timeline")
            line_chart = alt.Chart(timeline_df).mark_line(point=True).encode(x="date:T", y="activity_count:Q", tooltip=["date", "activity_count"])
            st.altair_chart(line_chart, use_container_width=True)
