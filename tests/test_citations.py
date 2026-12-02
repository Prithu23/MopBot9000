"""Citation checker tests. Plain code: no index, no LLM, no network."""

import pytest

from mopbot.citations import check_citations, parse_citations
from mopbot.rag.loader import load_documents

CIRCULAR_S2 = "warranty_circular_2025.md#2-revised-battery-coverage"
POLICY_P1 = "warranty_policy_2024.pdf#p1"
FAQ_BATTERY = "zephyr_faq.md#is-the-battery-covered-under-warranty"
MANUAL_P6 = "zephyr_s3_manual.pdf#p6"


@pytest.fixture(scope="module")
def chunks():
    return {c.chunk_id: c for c in load_documents()}


@pytest.fixture(scope="module")
def known_ids(chunks):
    return set(chunks)


@pytest.fixture
def retrieved(chunks):
    """Pretend retrieve() returned these four chunks."""
    return [chunks[i] for i in (FAQ_BATTERY, CIRCULAR_S2, POLICY_P1, MANUAL_P6)]


def kinds(report):
    return [e.kind for e in report.errors]


# --- parsing ---------------------------------------------------------------

def test_parse_single_citation():
    cits, bad = parse_citations(f'Six months [[{CIRCULAR_S2} | "reduced from 12 months to 6 months"]].')
    assert [(c.chunk_id, c.quote) for c in cits] == [(CIRCULAR_S2, "reduced from 12 months to 6 months")]
    assert bad == []


def test_parse_multiple_citations():
    answer = f'A [[{CIRCULAR_S2} | "one two three"]] and B [[{MANUAL_P6} | "four five six"]].'
    cits, _ = parse_citations(answer)
    assert [c.chunk_id for c in cits] == [CIRCULAR_S2, MANUAL_P6]


# --- the checks from expected_answers.md -------------------------------------

def test_real_citation_passes(retrieved, known_ids):
    answer = f'Coverage is 6 months [[{CIRCULAR_S2} | "reduced from 12 months to 6 months"]].'
    report = check_citations(answer, retrieved, known_ids)
    assert report.ok, report.errors


def test_fake_page_is_rejected(retrieved, known_ids):
    answer = '[[zephyr_s3_manual.pdf#p9 | "wipe the cliff sensors"]]'
    assert kinds(check_citations(answer, retrieved, known_ids)) == ["unknown_source"]


def test_fake_quote_is_rejected(retrieved, known_ids):
    answer = f'[[{POLICY_P1} | "battery is covered for 24 months"]]'
    assert kinds(check_citations(answer, retrieved, known_ids)) == ["quote_not_found"]


def test_real_but_not_retrieved_is_rejected(retrieved, known_ids):
    answer = '[[zephyr_faq.md#what-does-error-e02-mean | "The main brush is jammed"]]'
    assert kinds(check_citations(answer, retrieved, known_ids)) == ["not_retrieved"]


# --- other failure types ----------------------------------------------------

def test_no_citations_is_rejected(retrieved, known_ids):
    assert kinds(check_citations("Your battery is fine.", retrieved, known_ids)) == ["missing"]


@pytest.mark.parametrize("bad", [
    "[[warranty circular, section 2]]",
    f"[[{CIRCULAR_S2}]]",
    f"[[{CIRCULAR_S2} | reduced from 12 months]]",   # quote not in double quotes
])
def test_malformed_citation_is_rejected(bad, retrieved, known_ids):
    assert "malformed" in kinds(check_citations(bad, retrieved, known_ids))


def test_too_short_quote_is_rejected(retrieved, known_ids):
    answer = f'[[{CIRCULAR_S2} | "battery"]]'
    assert kinds(check_citations(answer, retrieved, known_ids)) == ["quote_too_short"]


def test_one_bad_citation_fails_the_whole_answer(retrieved, known_ids):
    answer = (f'[[{CIRCULAR_S2} | "reduced from 12 months to 6 months"]] '
              f'[[{POLICY_P1} | "battery is covered for 24 months"]]')
    report = check_citations(answer, retrieved, known_ids)
    assert not report.ok
    assert kinds(report) == ["quote_not_found"]


# --- quote matching is robust to formatting, not wording ----------------------

def test_quote_across_pdf_line_break_passes(retrieved, known_ids):
    # In the PDF text this phrase is split over two lines.
    answer = f'[[{MANUAL_P6} | "Wipe the four cliff sensors on the underside with a dry cloth"]]'
    assert check_citations(answer, retrieved, known_ids).ok


def test_quote_matching_ignores_case_and_bold(retrieved, known_ids):
    # The circular has **reduced from 12 months to 6 months** in bold.
    answer = f'[[{CIRCULAR_S2} | "Warranty period is Reduced From 12 Months"]]'
    assert check_citations(answer, retrieved, known_ids).ok


def test_paraphrase_is_not_a_quote(retrieved, known_ids):
    answer = f'[[{CIRCULAR_S2} | "cut down to six months"]]'
    assert kinds(check_citations(answer, retrieved, known_ids)) == ["quote_not_found"]


# --- stale-source warning ---------------------------------------------------

def test_citing_old_faq_warns_about_newer_circular(retrieved, known_ids):
    answer = f'[[{FAQ_BATTERY} | "The battery is covered for 12 months from purchase"]]'
    report = check_citations(answer, retrieved, known_ids)
    assert report.ok                                    # a warning, not an error
    assert any(CIRCULAR_S2 in w.detail for w in report.warnings)


def test_citing_newest_source_has_no_warning(retrieved, known_ids):
    answer = f'[[{CIRCULAR_S2} | "reduced from 12 months to 6 months"]]'
    assert check_citations(answer, retrieved, known_ids).warnings == []


def test_unrelated_older_source_has_no_warning(retrieved, known_ids):
    answer = f'[[{MANUAL_P6} | "Wipe the four cliff sensors"]]'
    assert check_citations(answer, retrieved, known_ids).warnings == []
