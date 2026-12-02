import streamlit as st
import requests, os
from dotenv import load_dotenv
load_dotenv()
API = os.getenv("APP_API_URL", "http://localhost:8000")

st.set_page_config(page_title="CampusHelp AI", page_icon="🎓", layout="wide")
st.title("🎓 CampusHelp AI")
st.caption("Evidence-grounded college helpdesk · Multi-agent collaboration · Human approval")

with st.sidebar:
    st.header("About this demo")
    st.write("Ask about attendance, examinations, fees or library rules. Responses are grounded in the sample college documents.")
    st.info("Uncertain answers, missing evidence and policy conflicts are sent to staff for approval.")
    st.write("API: " + API)

tab1, tab2 = st.tabs(["Student enquiry", "Staff approval desk"])
with tab1:
    st.subheader("Ask the campus helpdesk")
    with st.form("enquiry_form"):
        question = st.text_area("Your question", placeholder="Example: What is the minimum attendance required to appear for the semester examination?", height=110)
        student_email = st.text_input("Your email", value="student@example.edu")
        submitted = st.form_submit_button("Submit enquiry", type="primary")
    if submitted:
        if not question.strip(): st.warning("Enter your question first.")
        else:
            with st.spinner("Retrieving college documents and consulting the agents..."):
                try:
                    r = requests.post(f"{API}/api/enquiry", json={"question": question, "student_email": student_email}, timeout=300)
                    r.raise_for_status(); st.session_state["last_enquiry"] = r.json()
                except Exception as e: st.error(f"Could not process enquiry: {e}")
    rec = st.session_state.get("last_enquiry")
    if rec:
        st.divider(); st.subheader("Helpdesk result")
        st.caption(f"Enquiry ID: {rec['enquiry_id']}")
        st.markdown(rec.get("answer", "No answer returned."))
        c1, c2, c3 = st.columns(3)
        c1.metric("Confidence", f"{rec.get('confidence', 0):.0%}")
        c2.metric("A2A exchange", rec.get("a2a_status", "unknown"))
        c3.metric("Human review", "Required" if rec.get("requires_human") else "Standard review")
        if rec.get("citations"):
            st.markdown("**Citations returned by reviewer**")
            st.json(rec["citations"])
        if rec.get("passages"):
            with st.expander("Retrieved RAG passages"):
                for p in rec["passages"]:
                    st.markdown(f"**{p['source']} · {p['page_or_section']}** (similarity {p['score']})")
                    st.write(p["text"])
        if rec.get("a2a_result"):
            with st.expander("Separate A2A specialist response"):
                st.json(rec["a2a_result"])
        if rec.get("requires_human"):
            st.warning("Staff approval is required: " + (rec.get("escalation_reason") or "Review requested by workflow."))
        else:
            st.info("No exceptional conflict was detected. Staff can still review before email delivery.")

with tab2:
    st.subheader("Faculty / staff review queue")
    if st.button("Refresh enquiries"):
        st.rerun()
    try:
        records = requests.get(f"{API}/api/enquiries", timeout=10).json()
    except Exception as e:
        records = []; st.error(f"API unavailable: {e}")
    pending = [r for r in records if r.get("status") not in {"rejected", "approved_waiting_email", "email_sent"}]
    if not pending: st.info("No enquiries awaiting a decision.")
    for item in pending:
        with st.expander(f"{item['question'][:90]} · {item['status']} · {item['enquiry_id'][:8]}"):
            st.markdown("**Draft response**")
            st.write(item.get("answer", ""))
            st.write("**Escalation:** " + (item.get("escalation_reason") or "No escalation reason"))
            st.write("**Citations:**")
            st.json(item.get("citations", []))
            staff = st.text_input("Reviewer name", value="Faculty Reviewer", key=f"staff-{item['enquiry_id']}")
            comment = st.text_input("Review note (optional)", key=f"comment-{item['enquiry_id']}")
            col1, col2 = st.columns(2)
            if col1.button("Approve & send email", key=f"approve-{item['enquiry_id']}", type="primary"):
                try:
                    out = requests.post(f"{API}/api/enquiry/{item['enquiry_id']}/decision", json={"decision":"approve", "staff_name":staff, "staff_comment":comment}, timeout=30)
                    out.raise_for_status(); st.success("Approval recorded and n8n notification triggered. Verify actual inbox receipt below."); st.rerun()
                except Exception as e: st.error(str(e))
            if col2.button("Reject response", key=f"reject-{item['enquiry_id']}"):
                try:
                    out = requests.post(f"{API}/api/enquiry/{item['enquiry_id']}/decision", json={"decision":"reject", "staff_name":staff, "staff_comment":comment}, timeout=30)
                    out.raise_for_status(); st.warning("Rejection recorded. No email was sent."); st.rerun()
                except Exception as e: st.error(str(e))
    st.divider(); st.markdown("**Verify actual email receipt**")
    verify_id = st.text_input("Enquiry ID to verify", value=(st.session_state.get("last_enquiry") or {}).get("enquiry_id", ""))
    if st.button("Check test inbox"):
        try:
            result = requests.post(f"{API}/api/verify-email", json={"enquiry_id":verify_id}, timeout=45).json()
            if result.get("verified"): st.success("Email receipt verified in the configured IMAP inbox.")
            else: st.warning("Receipt not verified: " + result.get("reason", "Message not found yet."))
            st.json(result)
        except Exception as e: st.error(str(e))
