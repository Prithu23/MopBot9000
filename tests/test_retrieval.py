"""Retrieval tests built from tests/expected_answers.md.

Uses the real embedding model and a real Chroma index (built once per run).
"""

import pytest

from mopbot.rag.index import build_index, retrieve

K = 5

MANUAL = "zephyr_s3_manual.pdf"
FAQ = "zephyr_faq.md"
POLICY = "warranty_policy_2024.pdf"
CIRCULAR = "warranty_circular_2025.md"


@pytest.fixture(scope="session", autouse=True)
def index():
    """Rebuild the index once so tests always run against the current data/."""
    build_index()


def ids_for(question, k=K):
    return [r.chunk_id for r in retrieve(question, k=k)]


# (question, chunk_ids that must ALL be in the top K)
MUST_RETRIEVE = [
    ("What does error E04 mean?", [f"{MANUAL}#p6"]),
    ("What does error E03 mean?", [f"{MANUAL}#p6", f"{FAQ}#what-should-i-do-if-the-robot-shows-error-e03"]),
    ("Can I wash the HEPA filter?", [f"{MANUAL}#p4", f"{FAQ}#can-i-wash-the-hepa-filter"]),
    ("How big a threshold can it climb?", [f"{FAQ}#how-big-a-threshold-can-the-zephyr-s3-climb"]),
    ("How often should I replace the main brush?", [f"{MANUAL}#p4"]),
    ("My robot won't connect to Wi-Fi", [f"{MANUAL}#p5"]),
    ("How do I make a warranty claim?", [f"{POLICY}#p2"]),
    ("Can I replace the battery myself?", [f"{MANUAL}#p3", f"{FAQ}#can-i-replace-the-battery-myself"]),
    ("Does the S3 work with Alexa or Google Assistant?", [f"{FAQ}#does-the-robot-work-with-voice-assistants"]),
    ("Can I extend the battery warranty?", [f"{CIRCULAR}#4-optional-battery-care-plan"]),
]


@pytest.mark.parametrize("question,expected", MUST_RETRIEVE)
def test_expected_chunks_are_retrieved(question, expected):
    got = ids_for(question)
    missing = [e for e in expected if e not in got]
    assert not missing, f"{question!r}: missing {missing}, got {got}"


# (question, at least ONE of these must be in the top K)
ANY_OF = [
    ("How long does the battery last in Max mode?",
     [f"{MANUAL}#p1", f"{FAQ}#how-long-does-the-zephyr-s3-run-on-a-full-charge"]),
    ("Which Wi-Fi band does the S3 support?",
     [f"{MANUAL}#p1", f"{MANUAL}#p2", f"{FAQ}#which-wi-fi-networks-does-the-robot-support"]),
]


@pytest.mark.parametrize("question,options", ANY_OF)
def test_one_of_the_answering_chunks_is_retrieved(question, options):
    got = ids_for(question)
    assert any(o in got for o in options), f"{question!r}: none of {options} in {got}"


# --- the contradiction: both warranty documents must come back ----------------

def test_battery_warranty_question_retrieves_both_documents():
    got = ids_for("How long is the battery covered by warranty?")
    assert f"{POLICY}#p1" in got
    assert f"{CIRCULAR}#2-revised-battery-coverage" in got


def test_post_2025_purchase_retrieves_the_circular():
    got = ids_for("I bought my S3 on 10 April 2025. Is my battery covered at month 8?")
    assert f"{CIRCULAR}#2-revised-battery-coverage" in got


@pytest.mark.xfail(strict=True, reason=(
    "Known weakness: policy p.1 mixes three sections, so its embedding is diluted "
    "and it ranks low. Fix: split PDF pages by numbered section."))
def test_defective_threshold_retrieves_both_documents():
    got = ids_for("What capacity makes a battery defective?")
    assert f"{POLICY}#p1" in got
    assert f"{CIRCULAR}#2-revised-battery-coverage" in got


# --- shape of the results ----------------------------------------------------

def test_returns_k_results_sorted_by_score():
    results = retrieve("What does error E04 mean?", k=3)
    assert len(results) == 3
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_results_carry_citation_metadata():
    for r in retrieve("How long is the battery covered by warranty?", k=K):
        assert r.source and r.doc_date and r.text
        if r.source.endswith(".pdf"):
            assert isinstance(r.page, int) and r.section is None
        else:
            assert r.section and r.page is None
