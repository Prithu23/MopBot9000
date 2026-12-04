"""Policy Reviewer: check the Troubleshooting Agent's draft before the customer sees it.

Two layers, and the stricter result wins:
1. Plain-code rules: the team's citation checker, uncited sentences, and
   remedies promised without a warranty citation.
2. An LLM review that re-reads the warranty documents itself and checks the
   draft against the customer's purchase date.

Verdicts: approve -> send; correct -> back to the Troubleshooting Agent with
guidance; escalate -> hand to a human (missing evidence or a conflict).
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from mopbot.citations import check_citations
from mopbot.evidence import cited_ids, format_for_prompt, known_ids, search, to_chunks, uncited_sentences
from mopbot.agents.troubleshooter import Conflict
from mopbot.structured import ask

POLICY_SOURCES = {"warranty_policy_2024.pdf", "warranty_circular_2025.md"}
PROMISE_TYPES = {"repair", "replacement", "refund"}
PROMISE_WORDS = re.compile(
    r"\bfree\b|at no (cost|charge)|no questions asked|\brefund|"
    r"\bwe(?: will|'ll| can| are going to) (?:ship|send|replace|repair|refund|cover)", re.I)
NEGATION = re.compile(r"\b(cannot|can't|can not|not|unable|won't|no longer|isn't|aren't)\b", re.I)
POLICY_QUERIES = [
    "How long is the battery covered by warranty?",
    "Warranty coverage periods for the main unit and battery",
    "Revised battery coverage for products purchased on or after 1 March 2025",
    "Exclusions and what the warranty does not cover",
]

IssueType = Literal["unsupported_claim", "overpromise", "wrong_citation", "missing_citation",
                    "stale_source", "contradicted", "other"]


class Issue(BaseModel):
    type: IssueType
    detail: str


class Review(BaseModel):
    verdict: Literal["approve", "correct", "escalate"]
    issues: list[Issue] = Field(default_factory=list)
    guidance: str = Field("", description="Exact instructions for the Troubleshooting Agent if verdict is 'correct'.")
    conflicts: list[Conflict] = Field(default_factory=list)


SYSTEM = """You are the Policy Reviewer for Zephyr customer support. You did not write the draft.
Check it against the passages and the facts, and return a verdict.

- approve: every claim is supported by the cited passages and fits this customer.
- correct: something is wrong but the passages contain the right answer. Say exactly what to change in guidance.
  Use this for any promise (repair, replacement, refund, "free") that the warranty passages do not
  support for this customer's purchase date, and for claims that cite a stale or superseded document.
- escalate: the passages don't describe a solution to this specific problem, or the documents give
  different outcomes and the deciding fact (usually the purchase date) is unknown. For the second case,
  fill conflicts.

Precedence: a newer document replaces an older one only for the cases it says it applies to
(check its effective date and scope against the purchase date). Citing the superseded rule for a
customer it no longer applies to is "contradicted".
Only flag a conflict when the outcome for THIS customer actually differs between documents.

Next steps, advice to contact support, and restating the customer's own facts do not need citations.
Do not reject a draft over wording; reject it for wrong facts, unsupported promises or bad citations.
"Automatic rule findings" were found by code and are always real problems: include them in guidance."""


def months_since(iso: str | None, today: date) -> int | None:
    if not iso:
        return None
    d = date.fromisoformat(iso)
    return (today.year - d.year) * 12 + (today.month - d.month) - (today.day < d.day)


def rule_checks(draft: dict, pool: list[dict]) -> tuple[list[dict], list[dict]]:
    """Deterministic checks: no LLM involved. Returns (hard issues, warnings).

    Stale-source findings are warnings only: the older document can still be right
    for a customer who bought before the newer one took effect, so the LLM decides.
    """
    issues, warnings = [], []
    answer = draft.get("answer", "")
    report = check_citations(answer, to_chunks(pool), known_ids=known_ids())

    for e in report.errors:
        if e.kind == "missing" and not draft.get("can_answer", True):
            continue  # an honest "I can't answer" needs no citation
        issues.append({"type": "wrong_citation" if e.kind != "missing" else "missing_citation",
                       "detail": f"{e.kind}: {e.detail}" + (f" ({e.chunk_id})" if e.chunk_id else "")})
    for w in report.warnings:
        # Only a newer warranty document can make an older answer wrong (e.g. the 2025
        # circular vs the FAQ's "12 months"). Manual vs FAQ dates are days apart and both hold.
        newer = re.search(r"but newer (\S+)", w.detail)
        if newer and newer.group(1).split("#")[0] in POLICY_SOURCES:
            warnings.append({"type": "stale_source", "detail": w.detail})

    uncited = uncited_sentences(answer)
    promises = [s for s in uncited if PROMISE_WORDS.search(s) and not NEGATION.search(s)]
    if promises:
        issues.append({"type": "overpromise",
                       "detail": "Promise with no supporting citation: " + " | ".join(promises[:3])})
    others = [s for s in uncited if s not in promises]
    if draft.get("can_answer", True) and others:
        warnings.append({"type": "missing_citation",
                         "detail": "Sentences without a citation (fine if they are next steps): "
                                   + " | ".join(others[:3])})

    remedy = (draft.get("remedy") or {}).get("type")
    by_id = {c["chunk_id"]: c for c in pool}
    policy_cited = any(by_id.get(cid, {}).get("source") in POLICY_SOURCES for cid in cited_ids(answer))
    if remedy in PROMISE_TYPES and not policy_cited:
        issues.append({"type": "overpromise",
                       "detail": f"Offers a {remedy} without citing the warranty policy or circular."})
    return issues, warnings


def review(message: str, triage: dict, draft: dict, pool: list[dict], today: date | None = None):
    """Return (review dict, evidence pool used by the reviewer)."""
    today = today or date.today()
    # The reviewer reads only what the draft cites, plus the warranty terms it fetches
    # itself, rather than trusting the drafter's choice of evidence.
    cited = set(cited_ids(draft.get("answer", "")))
    review_pool = search(POLICY_QUERIES, k=2, pool=[c for c in pool if c["chunk_id"] in cited], limit=8)
    rules, warnings = rule_checks(draft, pool)

    facts = {
        "today": today.isoformat(),
        "purchase_date": triage.get("purchase_date"),
        "months_since_purchase": months_since(triage.get("purchase_date"), today),
    }
    user = (
        f"Customer message:\n{message}\n\nFacts: {facts}\n\n"
        f"Draft (can_answer={draft.get('can_answer')}, remedy={draft.get('remedy')}, "
        f"gaps={draft.get('gaps')}, drafter_conflicts={draft.get('conflicts')}):\n{draft.get('answer')}\n\n"
        f"Automatic rule findings (must be fixed): {rules or 'none'}\n"
        f"Warnings (check against the purchase date): {warnings or 'none'}\n\n"
        f"Passages:\n{format_for_prompt(review_pool)}"
    )
    out = ask(Review, SYSTEM, user).model_dump()
    out["rule_issues"] = rules
    out["warnings"] = warnings
    out["facts"] = facts

    verdict = out["verdict"]
    if not out["conflicts"] and draft.get("conflicts"):
        out["conflicts"] = draft["conflicts"]

    if out["conflicts"]:
        verdict = "escalate"
        out["escalation"] = {"reason": "conflict",
                             "detail": "; ".join(c["topic"] for c in out["conflicts"])}
    elif not draft.get("can_answer", True) or not pool:
        verdict = "escalate"
        out["escalation"] = {"reason": "missing_evidence",
                             "detail": "; ".join(draft.get("gaps") or ["No documented solution."])}
    elif rules and verdict == "approve":
        verdict = "correct"
        out["guidance"] = (out.get("guidance") or "") + " Fix the automatic rule findings: " + \
            "; ".join(i["detail"] for i in rules)

    if verdict == "escalate" and not out.get("escalation"):
        out["escalation"] = {"reason": "missing_evidence",
                             "detail": out.get("guidance") or "The reviewer could not verify the answer."}
    out["verdict"] = verdict
    return out, review_pool
