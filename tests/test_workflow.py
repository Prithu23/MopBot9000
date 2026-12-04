"""Tests for the Troubleshooting Agent, Policy Reviewer and LangGraph workflow.

No API calls: the LLM steps are replaced with scripted fakes, while the real
index, citation checker and reviewer rules run. Part of `pytest -m "not llm"`.
"""

from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from mopbot import graph
from mopbot.agents import reviewer, troubleshooter
from mopbot.agents.reviewer import Review
from mopbot.evidence import render, search, uncited_sentences
from mopbot.rag.index import build_index

CIRCULAR_COVER = "warranty_circular_2025.md#2-revised-battery-coverage"
GOOD = ('The battery warranty period is reduced from 12 months to 6 months '
        f'[[{CIRCULAR_COVER} | "reduced from 12 months to 6 months"]].')


@pytest.fixture(scope="module")
def pool():
    build_index()
    return search(["How long is the battery covered by warranty?",
                   "Revised battery coverage for products purchased on or after 1 March 2025"], k=4)


def draft(answer=GOOD, can_answer=True, remedy="none", conflicts=None):
    return {"can_answer": can_answer, "answer": answer, "remedy": {"type": remedy, "detail": ""},
            "gaps": [], "conflicts": conflicts or []}


# ---- evidence helpers -------------------------------------------------------

def test_citation_right_after_a_sentence_counts_for_that_sentence():
    text = 'The battery is covered for six months here. [[a#b | "x y z"]]\nRestart it.'
    assert uncited_sentences(text) == []


def test_render_turns_chunk_ids_into_readable_citations(pool):
    assert render(GOOD, pool).endswith(f"[{CIRCULAR_COVER.split('#')[0]}, \"2. Revised battery coverage\"].")


def test_clean_replaces_typographic_hyphens_and_spaces():
    assert troubleshooter.clean("Re‑install on 1 March") == "Re-install on 1 March"


# ---- reviewer rules (plain code) -------------------------------------------

def test_supported_answer_has_no_rule_issues(pool):
    issues, _ = reviewer.rule_checks(draft(), pool)
    assert issues == []


def test_free_replacement_promise_is_an_overpromise(pool):
    d = draft(f"{GOOD}\n\n{troubleshooter.FAULT_TEXT}", remedy="replacement")
    types = {i["type"] for i in reviewer.rule_checks(d, pool)[0]}
    assert "overpromise" in types


def test_invented_chunk_is_a_wrong_citation(pool):
    d = draft('Covered for 2 years [[zephyr_s3_manual.pdf#p9 | "covered for two years"]].')
    assert any(i["type"] == "wrong_citation" for i in reviewer.rule_checks(d, pool)[0])


def test_paraphrased_quote_is_a_wrong_citation(pool):
    d = draft(f'Six months of cover [[{CIRCULAR_COVER} | "battery is protected for half a year"]].')
    assert any("quote_not_found" in i["detail"] for i in reviewer.rule_checks(d, pool)[0])


def test_honest_cant_answer_needs_no_citation(pool):
    assert reviewer.rule_checks(draft("I can't find E09 in our documents.", can_answer=False), pool)[0] == []


@pytest.mark.parametrize("llm_verdict, d, expected", [
    ("approve", draft(), "approve"),
    ("approve", draft(f"{GOOD} {troubleshooter.FAULT_TEXT}", remedy="replacement"), "correct"),  # rules win
    ("approve", draft(can_answer=False), "escalate"),                                            # missing evidence
    ("approve", draft(conflicts=[{"topic": "battery warranty", "claims": ["a", "b"],
                                  "deciding_fact": "purchase date"}]), "escalate"),              # conflict
])
def test_reviewer_takes_the_stricter_outcome(monkeypatch, pool, llm_verdict, d, expected):
    monkeypatch.setattr(reviewer, "ask", lambda *a, **k: Review(verdict=llm_verdict))
    out, _ = reviewer.review("msg", {"purchase_date": None}, d, pool)
    assert out["verdict"] == expected
    if expected == "escalate":
        assert out["escalation"]["reason"] in {"missing_evidence", "conflict"}


def test_months_since():
    from datetime import date
    assert reviewer.months_since("2025-04-10", date(2025, 12, 9)) == 7
    assert reviewer.months_since("2025-04-10", date(2025, 12, 10)) == 8
    assert reviewer.months_since(None, date.today()) is None


# ---- graph -------------------------------------------------------------------

@pytest.fixture
def run(monkeypatch, pool):
    """Wire the graph to scripted agents. Returns (invoke, calls)."""
    calls = {"drafts": [], "verdicts": []}

    monkeypatch.setattr(graph, "ensure_index", lambda: None)
    monkeypatch.setattr(graph, "triage", lambda msg, today=None: SimpleNamespace(model_dump=lambda: {
        "issue_type": "warranty", "model": "Zephyr S3", "error_code": None,
        "purchase_date": "2025-04-10", "customer_request": msg}))
    monkeypatch.setattr(troubleshooter, "gather", lambda msg, t: pool)

    def fake_draft(msg, t, p, feedback=None, inject_fault=False, previous=None):
        calls["drafts"].append({"feedback": feedback, "inject_fault": inject_fault})
        return draft()

    def fake_review(msg, t, d, p, today=None):
        v = calls["verdicts"].pop(0)
        out = {"verdict": v, "issues": [], "rule_issues": [], "guidance": f"fix {len(calls['drafts'])}",
               "conflicts": []}
        if v == "escalate":
            out["escalation"] = {"reason": "missing_evidence", "detail": "E09 not documented"}
        return out, p

    monkeypatch.setattr(troubleshooter, "draft", fake_draft)
    monkeypatch.setattr(reviewer, "review", fake_review)
    app = graph.build(MemorySaver())

    def invoke(verdicts, inject_fault=False, tid="T-1"):
        calls["verdicts"] = list(verdicts)
        cfg = {"configurable": {"thread_id": tid}}
        app.invoke({"ticket_id": tid, "customer_message": "battery died", "inject_fault": inject_fault,
                    "trace": []}, cfg)
        return app, cfg

    return invoke, calls


def test_approved_answer_is_sent_with_readable_citations(run):
    invoke, calls = run
    app, cfg = invoke(["approve"])
    s = app.get_state(cfg).values
    assert s["status"] == "answered"
    assert "[[" not in s["final_answer"] and "warranty_circular_2025.md" in s["final_answer"]
    assert [t["agent"] for t in s["trace"]] == ["Triage Agent", "Troubleshooting Agent", "Policy Reviewer", "Workflow"]


def test_correction_sends_feedback_back_and_fault_only_in_first_round(run):
    invoke, calls = run
    app, cfg = invoke(["correct", "approve"], inject_fault=True)
    assert app.get_state(cfg).values["status"] == "answered"
    assert calls["drafts"] == [{"feedback": None, "inject_fault": True},
                               {"feedback": "fix 1", "inject_fault": False}]


def test_too_many_corrections_escalate(run):
    invoke, calls = run
    app, cfg = invoke(["correct"] * (graph.MAX_CORRECTIONS + 1))
    s = app.get_state(cfg).values
    assert len(calls["drafts"]) == graph.MAX_CORRECTIONS + 1
    assert s["status"] == "escalated"
    assert s["escalation"]["reason"] == "unresolved_after_corrections"


def test_escalation_waits_for_a_human_then_resumes(run):
    invoke, calls = run
    app, cfg = invoke(["escalate"])
    snap = app.get_state(cfg)
    assert snap.next == ("human_review",)
    assert snap.values["status"] == "escalated"
    assert "ticket T-1" in snap.values["final_answer"]

    app.invoke(Command(resume={"resolution": "Update firmware to 3.2.", "reviewer": "Priya"}), cfg)
    s = app.get_state(cfg).values
    assert s["status"] == "resolved_by_human"
    assert s["final_answer"].endswith("**Update from Priya:** Update firmware to 3.2.")
    assert s["trace"][-1]["agent"] == "Human reviewer"


def test_agent_failure_escalates_instead_of_crashing(run, monkeypatch):
    invoke, calls = run

    def broken(*a, **k):
        raise RuntimeError("Groq is down")

    monkeypatch.setattr(reviewer, "review", broken)
    app, cfg = invoke([])
    s = app.get_state(cfg).values
    assert s["status"] == "escalated"
    assert s["escalation"]["reason"] == "agent_error"
    assert "Groq is down" in s["escalation"]["detail"]


def test_refusing_a_free_replacement_is_not_a_promise(pool):
    d = draft(f"{GOOD}\nSo the battery is outside warranty and we cannot provide a free replacement.")
    assert reviewer.rule_checks(d, pool)[0] == []
