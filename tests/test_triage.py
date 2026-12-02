"""Triage Agent tests.

The validator tests are plain code. The tests marked `llm` call Groq, so they
are skipped when GROQ_API_KEY isn't set. Run only the fast ones with:
    pytest -m "not llm"
"""

import os
from datetime import date

import pytest
from dotenv import load_dotenv

from mopbot.agents.triage import TriageResult, triage, triage_node

load_dotenv()
needs_groq = pytest.mark.skipif(not os.getenv("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
TODAY = date(2026, 12, 2)   # fixed, so relative dates give the same answer every run


# --- validators: no LLM needed ---------------------------------------------

def make(**overrides):
    fields = {"issue_type": "general", "customer_request": "x"} | overrides
    return TriageResult(**fields)


@pytest.mark.parametrize("raw,expected", [
    ("E03", "E03"), ("e3", "E03"), ("error 4", "E04"), ("E10", "E10"), ("no code", None), (None, None),
])
def test_error_code_is_normalized(raw, expected):
    assert make(error_code=raw).error_code == expected


@pytest.mark.parametrize("raw,expected", [
    ("2025-04-12", "2025-04-12"), ("12 April 2025", None), ("2025-13-01", None), (None, None),
])
def test_purchase_date_must_be_iso(raw, expected):
    assert make(purchase_date=raw).purchase_date == expected


# --- real LLM calls ---------------------------------------------------------

@pytest.mark.llm
@needs_groq
@pytest.mark.parametrize("message,issue_type,model,error_code,purchase_date", [
    ("My Zephyr S3 shows E03 and won't charge", "error_code", "Zephyr S3", "E03", None),
    ("I bought my S3 on 12 April 2025, battery died. Is it covered?", "warranty", "Zephyr S3", None, "2025-04-12"),
    ("My robot is making a weird noise", "hardware", None, None, None),
])
def test_triage_samples(message, issue_type, model, error_code, purchase_date):
    r = triage(message, today=TODAY)
    assert r.issue_type == issue_type
    assert r.model == model
    assert r.error_code == error_code
    assert r.purchase_date == purchase_date
    assert r.customer_request


@pytest.mark.llm
@needs_groq
def test_relative_purchase_date_uses_today():
    r = triage("My S3 shows error 4. I bought it last March.", today=TODAY)
    assert r.error_code == "E04"
    assert r.purchase_date == "2026-03-01"


@pytest.mark.llm
@needs_groq
def test_triage_node_updates_state():
    update = triage_node({"customer_message": "E07 on my Zephyr S3"})
    assert isinstance(update["triage"], TriageResult)
    assert update["triage"].error_code == "E07"
