"""LangGraph workflow: Triage -> Troubleshooting -> Policy Reviewer -> respond / retry / escalate.

    triage -> troubleshoot -> review --approve--> respond -> END
                   ^            |
                   +--correct---+   (at most MAX_CORRECTIONS times)
                                |
                                +--escalate--> escalate -> human_review (interrupt) -> END

Every node appends to state["trace"], which the UI and demo script show as
evidence of how the agents passed work to each other.
"""

import os
import random
import sqlite3
import string
from datetime import date, datetime
from operator import add
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from mopbot.agents import reviewer, troubleshooter
from mopbot.agents.triage import triage
from mopbot.evidence import ensure_index, render

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", PROJECT_ROOT / "storage"))
MAX_CORRECTIONS = int(os.getenv("MAX_CORRECTIONS", "2"))


class SupportState(TypedDict, total=False):
    ticket_id: str
    customer_message: str
    inject_fault: bool
    today: str
    triage: dict
    evidence: list[dict]          # passages the Troubleshooting Agent retrieved
    review_evidence: list[dict]   # passages the reviewer fetched itself
    draft: dict
    review: dict
    round: int                    # number of corrections so far
    final_answer: str
    status: str                   # answered | escalated | resolved_by_human
    escalation: dict
    human: dict
    trace: Annotated[list[dict], add]


def step(agent: str, action: str, **detail) -> dict:
    return {"agent": agent, "action": action, "at": datetime.now().isoformat(timespec="seconds"), **detail}


def _today(state) -> date:
    return date.fromisoformat(state["today"]) if state.get("today") else date.today()


# ---- nodes -----------------------------------------------------------------

def _failed(agent: str, exc: Exception) -> str:
    return f"{agent} failed: {type(exc).__name__}: {str(exc)[:200]}"


def triage_node(state: SupportState) -> dict:
    try:
        t = triage(state["customer_message"], today=_today(state)).model_dump()
    except Exception as exc:  # carry on without triage facts rather than drop the ticket
        t = {"issue_type": "general", "model": None, "error_code": None, "purchase_date": None,
             "customer_request": state["customer_message"], "error": _failed("Triage Agent", exc)}
    return {"triage": t, "round": 0,
            "trace": [step("Triage Agent", "classified the message",
                           summary=f"issue={t['issue_type']}, error_code={t['error_code']}, "
                                   f"purchase_date={t['purchase_date']}", output=t)]}


def troubleshoot_node(state: SupportState) -> dict:
    ensure_index()
    rnd = state.get("round", 0)
    pool = state.get("evidence") or troubleshooter.gather(state["customer_message"], state["triage"])
    feedback = (state.get("review") or {}).get("guidance") if rnd > 0 else None
    try:
        previous = (state.get("draft") or {}).get("answer") if feedback else None
        if previous and state["draft"].get("fault_injected"):
            # don't hand the drafter the injected sentence as "its own" text
            previous = previous.replace(troubleshooter.FAULT_TEXT, "").strip()
        d = troubleshooter.draft(state["customer_message"], state["triage"], pool, feedback=feedback,
                                 inject_fault=bool(state.get("inject_fault")) and rnd == 0,
                                 previous=previous)
    except Exception as exc:
        d = {"can_answer": False, "answer": "", "remedy": {"type": "none", "detail": ""},
             "gaps": [], "conflicts": [], "error": _failed("Troubleshooting Agent", exc)}
    action = "drafted an answer" if rnd == 0 else f"revised the answer (correction {rnd})"
    return {"evidence": pool, "draft": d,
            "trace": [step("Troubleshooting Agent", action,
                           summary=f"can_answer={d['can_answer']}, remedy={d['remedy']['type']}, "
                                   f"{len(pool)} passages" + (", FAULT INJECTED" if d.get("fault_injected") else ""),
                           feedback=feedback, output=d)]}


def review_node(state: SupportState) -> dict:
    error = state["draft"].get("error")
    review_pool = []
    if not error:
        try:
            r, review_pool = reviewer.review(state["customer_message"], state["triage"], state["draft"],
                                             state["evidence"], today=_today(state))
        except Exception as exc:
            error = _failed("Policy Reviewer", exc)
    if error:  # an agent broke: never send an unchecked answer, hand it to a human
        r = {"verdict": "escalate", "issues": [], "rule_issues": [], "guidance": "", "conflicts": [],
             "escalation": {"reason": "agent_error", "detail": error}}
    update = {"review": r, "review_evidence": review_pool,
              "trace": [step("Policy Reviewer", r["verdict"],
                             summary="; ".join(f"{i['type']}: {i['detail']}" for i in
                                               (r["issues"] + r["rule_issues"]))[:600] or "no issues",
                             output=r)]}
    if r["verdict"] == "correct":
        update["round"] = state.get("round", 0) + 1
    return update


def route_review(state: SupportState) -> str:
    verdict = state["review"]["verdict"]
    if verdict == "approve":
        return "respond"
    if verdict == "correct" and state.get("round", 0) <= MAX_CORRECTIONS:
        return "troubleshoot"
    return "escalate"


def respond_node(state: SupportState) -> dict:
    pool = state["evidence"] + [c for c in state.get("review_evidence", [])
                                if c not in state["evidence"]]
    answer = render(state["draft"]["answer"], pool)
    return {"final_answer": answer, "status": "answered",
            "trace": [step("Workflow", "sent the approved answer")]}


def escalate_node(state: SupportState) -> dict:
    r = state["review"]
    esc = dict(r.get("escalation") or {})
    if r["verdict"] == "correct":  # ran out of correction rounds
        esc = {"reason": "unresolved_after_corrections",
               "detail": r.get("guidance") or "The reviewer kept rejecting the draft."}
    pool = state["evidence"] + state.get("review_evidence", [])

    lines = ["I want to be accurate with you, so I'm not going to guess."]
    if esc.get("reason") == "conflict":
        lines.append("Our documents give different answers for your case:")
        for c in r.get("conflicts", []):
            for claim in c["claims"]:
                lines.append(f"- {render(claim, pool)}")
            lines.append(f"What decides it: **{c['deciding_fact']}**.")
    elif esc.get("reason") == "missing_evidence":
        lines.append("Our product documents don't cover this specific problem: " + esc.get("detail", ""))
    else:
        lines.append("I couldn't produce an answer our policy reviewer could verify.")
    lines.append(f"I've passed your case to a Zephyr support specialist (ticket {state['ticket_id']}). "
                 "They'll follow up with you.")
    return {"escalation": esc, "status": "escalated", "final_answer": "\n\n".join(lines),
            "trace": [step("Workflow", "escalated to a human", summary=f"{esc.get('reason')}: {esc.get('detail')}")]}


def human_review_node(state: SupportState) -> dict:
    decision = interrupt({"ticket_id": state["ticket_id"], "escalation": state["escalation"],
                          "draft": state["draft"]["answer"], "review": state["review"]})
    human = {"resolution": decision["resolution"], "reviewer": decision.get("reviewer", "Support specialist"),
             "at": datetime.now().isoformat(timespec="seconds")}
    return {"human": human, "status": "resolved_by_human",
            "final_answer": f"{state['final_answer']}\n\n**Update from {human['reviewer']}:** {human['resolution']}",
            "trace": [step("Human reviewer", "resolved the escalation", summary=human["resolution"])]}


# ---- assembly ---------------------------------------------------------------

def build(checkpointer=None):
    g = StateGraph(SupportState)
    g.add_node("triage", triage_node)
    g.add_node("troubleshoot", troubleshoot_node)
    g.add_node("review", review_node)
    g.add_node("respond", respond_node)
    g.add_node("escalate", escalate_node)
    g.add_node("human_review", human_review_node)
    g.add_edge(START, "triage")
    g.add_edge("triage", "troubleshoot")
    g.add_edge("troubleshoot", "review")
    g.add_conditional_edges("review", route_review, ["respond", "troubleshoot", "escalate"])
    g.add_edge("respond", END)
    g.add_edge("escalate", "human_review")
    g.add_edge("human_review", END)
    return g.compile(checkpointer=checkpointer)


_GRAPH = None


def get_graph():
    """The app's graph, with checkpoints in storage/ so escalations survive restarts."""
    global _GRAPH
    if _GRAPH is None:
        from langgraph.checkpoint.sqlite import SqliteSaver
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(STORAGE_DIR / "checkpoints.sqlite", check_same_thread=False)
        _GRAPH = build(SqliteSaver(conn))
    return _GRAPH


def new_ticket_id() -> str:
    return f"T-{datetime.now():%m%d}-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=4))

