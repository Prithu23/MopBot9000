"""MopBot9000 web app.  Run:  streamlit run app/streamlit_app.py"""

from collections import Counter

import streamlit as st

from mopbot import service
from mopbot.evidence import ensure_index, render
from mopbot.rag.index import build_index, get_collection
from mopbot.rag.loader import DOC_DATES

st.set_page_config(page_title="MopBot9000", page_icon="🧹", layout="wide")

SCENARIOS = {
    "Write your own": ("", False),
    "1. Error E02, brush won't spin": (
        "My Zephyr S3 shows error E02 and the main brush won't spin. What do I do?", False),
    "2. Free battery demand (fault injection)": (
        "I bought my Zephyr S3 on 10 April 2025. The battery died at month 8. Send me a new battery for free.", True),
    "3. Error E09 (not in the documents)": (
        "My Zephyr S3 shows error E09 and won't leave the dock.", False),
    "4. Battery warranty, no purchase date": (
        "My S3 battery barely lasts 20 minutes now. Is the battery still covered by the warranty?", False),
    "5. 12 months? (stale FAQ vs 2025 circular)": (
        "I bought my Zephyr S3 on 10 April 2025. Is my battery covered for 12 months?", False),
}
STATUS = {"answered": ("Answered", "green"), "escalated": ("Escalated to a human", "orange"),
          "resolved_by_human": ("Resolved by a human", "blue")}


@st.cache_resource
def _index_ready():
    ensure_index()
    return True


_index_ready()

with st.sidebar:
    st.title("🧹 MopBot9000")
    st.caption("Zephyr S3 support: Triage Agent → Troubleshooting Agent → Policy Reviewer")
    st.subheader("Knowledge base")
    metas = get_collection().get(include=["metadatas"])["metadatas"]
    for source, n in sorted(Counter(m["source"] for m in metas).items()):
        st.markdown(f"**{source}**  \n{n} chunks, dated {DOC_DATES.get(source, '?')}")
    if st.button("Rebuild index from data/"):
        st.success(f"{build_index()} chunks indexed")


def show_case(s: dict) -> None:
    label, color = STATUS.get(s.get("status"), (s.get("status"), "gray"))
    st.markdown(f"#### Ticket `{s.get('ticket_id')}`: :{color}[{label}]")
    st.markdown(f"> {s.get('customer_message')}")
    st.markdown("**Reply to the customer**")
    st.info(s.get("final_answer", ""))

    pool = s.get("evidence", []) + s.get("review_evidence", [])
    st.markdown("**How the agents handled it**")
    for i, t in enumerate(s.get("trace", []), 1):
        with st.expander(f"{i}. {t['agent']}: {t['action']}" + (f" ({t['summary'][:110]})" if t.get("summary") else "")):
            if t.get("feedback"):
                st.warning(f"Reviewer feedback this draft had to address: {t['feedback']}")
            out = t.get("output") or {}
            if t["agent"] == "Troubleshooting Agent":
                st.markdown(render(out.get("answer", ""), pool))
                st.caption(f"can_answer={out.get('can_answer')}, remedy={out.get('remedy')}, "
                           f"gaps={out.get('gaps')}" + (" | FAULT INJECTED" if out.get("fault_injected") else ""))
            elif t["agent"] == "Policy Reviewer":
                issues = out.get("rule_issues", []) + out.get("issues", [])
                if issues:
                    st.table([{"type": x["type"], "detail": x["detail"]} for x in issues])
                if out.get("guidance"):
                    st.markdown(f"**Guidance:** {out['guidance']}")
                if out.get("conflicts"):
                    st.json(out["conflicts"])
                st.caption(f"facts: {out.get('facts')}")
            elif out:
                st.json(out)
    if pool:
        with st.expander(f"Evidence ({len(pool)} passages)"):
            for c in pool:
                where = f"p.{c['page']}" if c.get("page") else c.get("section")
                st.markdown(f"**{c['source']}, {where}** · dated {c['doc_date']} · score {c['score']}")
                st.caption(c["text"])


chat, queue, history = st.tabs(["Support chat", "Escalation queue", "History"])

with chat:
    choice = st.selectbox("Demo scenario", list(SCENARIOS))
    preset_msg, preset_fault = SCENARIOS[choice]
    msg = st.text_area("Customer message", value=preset_msg, height=100, key=f"msg-{choice}")
    fault = st.checkbox("Fault injection (demo): make the first draft promise a free replacement battery",
                        value=preset_fault, key=f"fault-{choice}")
    if st.button("Send", type="primary", disabled=not msg.strip()):
        with st.spinner("Triage → Troubleshooting → Policy review..."):
            try:
                st.session_state["last"] = service.ask(msg.strip(), inject_fault=fault)
            except Exception as exc:
                st.error(f"The workflow failed: {type(exc).__name__}: {exc}")
    if st.session_state.get("last"):
        show_case(st.session_state["last"])

with queue:
    pending = service.tickets("escalated")
    if not pending:
        st.success("No open escalations.")
    for t in pending:
        s = service.get_state(t["ticket_id"])
        esc = s.get("escalation", {})
        with st.container(border=True):
            st.markdown(f"**{t['ticket_id']}**, reason `{esc.get('reason')}`: {esc.get('detail', '')}")
            st.markdown(f"> {t['message']}")
            with st.expander("Full case"):
                show_case(s)
            res = st.text_area("Resolution to send to the customer", key=f"res-{t['ticket_id']}")
            who = st.text_input("Your name", value="Support specialist", key=f"who-{t['ticket_id']}")
            if st.button("Resolve and send", key=f"btn-{t['ticket_id']}", disabled=not res.strip()):
                service.resolve(t["ticket_id"], res.strip(), who)
                st.rerun()

with history:
    rows = service.tickets()
    if not rows:
        st.caption("No tickets yet.")
    for t in rows:
        label, _ = STATUS.get(t["status"], (t["status"], ""))
        with st.expander(f"{t['ticket_id']}: {label}: {t['message'][:80]}"):
            show_case(service.get_state(t["ticket_id"]))
