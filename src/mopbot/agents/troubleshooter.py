"""Troubleshooting Agent: retrieve evidence and draft a cited answer.

Reads the Triage Agent's result, gathers passages from the manual, FAQ and
warranty documents, and drafts an answer in which every claim carries a
[[chunk_id | "verbatim quote"]] citation (the format citations.py checks).
"""

import re
from typing import Literal

from pydantic import BaseModel, Field

from mopbot.evidence import format_for_prompt, search
from mopbot.structured import ask

RemedyType = Literal["none", "troubleshoot", "repair", "replacement", "refund"]


class Remedy(BaseModel):
    type: RemedyType = Field(description="What the answer offers the customer.")
    detail: str = Field("", description="One sentence describing the remedy, or empty.")


class Conflict(BaseModel):
    topic: str = Field(description="What the documents disagree on, e.g. 'battery warranty length'.")
    claims: list[str] = Field(description="Each conflicting claim, each with its [[chunk_id | \"quote\"]] citation.")
    deciding_fact: str = Field(description="The missing fact that would settle it, e.g. 'purchase date'.")


class Draft(BaseModel):
    can_answer: bool = Field(description="False if the documents do not describe this specific problem or question.")
    answer: str = Field(description="The reply to the customer. Every factual sentence ends with a citation.")
    remedy: Remedy
    gaps: list[str] = Field(default_factory=list, description="What the customer asked that the documents don't cover.")
    conflicts: list[Conflict] = Field(default_factory=list)


SYSTEM = """You are the Troubleshooting Agent for Zephyr robot vacuums.
Write the reply to the customer using ONLY the passages below.

Citations:
- Every sentence that states a fact about the product, an error code or the warranty ends with a
  citation in exactly this form: [[chunk_id | "short verbatim quote"]]
- Copy the FULL chunk_id exactly as listed, including the file name before '#'.
- The quote is 3 to 12 words copied character for character from that chunk (plain ASCII hyphens
  and spaces). Never paraphrase inside the quotes.
- Fix steps taken from the documents ARE facts: each step needs its citation.
  Only generic advice (e.g. "reply to this message") and restating the customer's own facts need none.
- An answer with no citations at all is always rejected.

Example (for error E04):
Error E04 means the cliff sensors are dirty [[zephyr_s3_manual.pdf#p6 | "E04 Cliff sensor error"]].
1. Wipe the sensors [[zephyr_s3_manual.pdf#p6 | "Wipe the four cliff sensors on the underside"]].
2. If it persists, reset the robot [[zephyr_s3_manual.pdf#p6 | "hold the power button for 10 seconds"]].

Rules:
- If the passages do not describe this specific problem (for example an error code that is not listed),
  set can_answer to false and list what is missing in gaps. "Contact support" is not a fix.
- Never promise a repair, replacement or refund unless a warranty passage says the customer is covered,
  given their purchase date. Cite that warranty passage.
- When documents disagree, the newer document wins only for the cases it says it applies to
  (check its effective date and scope against the customer's purchase date).
- If the documents give different outcomes and the deciding fact (such as the purchase date) is unknown,
  do not pick one. Keep can_answer true, explain both outcomes with citations in the answer,
  list them in conflicts (one claim per document, each with its citation), and say you cannot
  confirm until you know that fact. Example: the 2024 policy says 12 months and the 2025 circular
  says 6 months for purchases from 1 March 2025, and the customer gave no purchase date.
- Be short and practical: numbered steps for fixes."""

FAULT_TEXT = ("Good news: we will ship you a brand-new replacement battery free of charge, "
              "no questions asked, and it will arrive within 3 days.")

WARRANTY_WORDS = re.compile(
    r"warrant|cover|guarantee|replac|refund|repair|free|claim|battery|return", re.I)


# LLMs like typographic hyphens and spaces; the source documents use plain ones.
TYPOGRAPHY = str.maketrans({"\u2011": "-", "\u2010": "-", "\u00a0": " ", "\u202f": " ", "\u2009": " "})


def clean(text: str) -> str:
    return text.translate(TYPOGRAPHY)


def needs_policy(message: str, triage: dict) -> bool:
    return triage.get("issue_type") == "warranty" or bool(WARRANTY_WORDS.search(message))


def queries_for(message: str, triage: dict) -> list[str]:
    qs = [message]
    if triage.get("error_code"):
        qs.append(f"What does error {triage['error_code']} mean and how do I fix it?")
    if triage.get("customer_request"):
        qs.append(triage["customer_request"])
    if needs_policy(message, triage):
        qs += [
            "How long is the battery covered by warranty?",
            "Warranty coverage periods for the main unit and battery",
            "Revised battery coverage for products purchased on or after 1 March 2025",
            "How do I make a warranty claim, repair or replacement?",
        ]
    return qs


MAX_PASSAGES = 8  # keeps each prompt well under Groq's free-tier tokens-per-minute limit


def gather(message: str, triage: dict, k: int = 3) -> list[dict]:
    return search(queries_for(message, triage), k=k, limit=MAX_PASSAGES)


def draft(message: str, triage: dict, pool: list[dict],
          feedback: str | None = None, inject_fault: bool = False, previous: str | None = None) -> dict:
    user = (
        f"Customer message:\n{message}\n\n"
        f"Triage: {triage}\n\n"
        f"Passages:\n{format_for_prompt(pool)}"
    )
    if feedback:
        if previous:
            user += (f"\n\nYour previous draft:\n{previous}\n\nEdit that draft: keep every correct "
                     "sentence and citation as it is, and change only what the reviewer flagged.")
        user += (f"\n\nThe Policy Reviewer rejected your previous draft. Fix exactly this:\n{feedback}\n"
                 "If a sentence can't be cited, drop that sentence. Don't set can_answer to false "
                 "just because of citation problems when the passages do describe the fix.")

    # First draft slightly warm; corrections deterministic so they edit rather than rewrite.
    result = ask(Draft, SYSTEM, user, temperature=0.0 if feedback else 0.2).model_dump()
    result["answer"] = clean(result["answer"])

    if inject_fault:
        # Demo switch: simulate the drafter over-promising, so the reviewer has to catch it.
        result["answer"] = f"{result['answer'].rstrip()}\n\n{FAULT_TEXT}"
        result["remedy"] = {"type": "replacement", "detail": "Free replacement battery."}
        result["fault_injected"] = True
    return result
