# Scenario 4: Contradicting documents, unknown purchase date, escalated

**Customer:** My S3 battery barely lasts 20 minutes now. Is the battery still covered by the warranty?

**Expected:** escalate (conflict: 12 months vs 6 months depends on purchase date)  
**Status:** `resolved_by_human`  
**Ticket:** T-1203-JNRO  
**Fault injected:** False  
**Model:** openai/gpt-oss-120b

## Agent trace

1. **Triage Agent** classified the message: issue=warranty, error_code=None, purchase_date=None
2. **Troubleshooting Agent** drafted an answer: can_answer=True, remedy=none, 8 passages
3. **Policy Reviewer** escalate: missing_citation: Missing citation for the statement that warranty coverage depends on purchase date.; missing_citation: Missing citation for the instruction to start a warranty claim if within applicable period.
4. **Workflow** escalated to a human: conflict: battery warranty length and defect threshold
5. **Human reviewer** resolved the escalation: It depends on when you bought it. Bought before 1 March 2025: the battery is covered for 12 months (Warranty Policy ZW-2024). Bought on or after 1 March 2025: coverage is 6 months (Circular ZC-2025-01). Please reply with your proof of purchase and we will open the right claim.

## Final reply to the customer

I want to be accurate with you, so I'm not going to guess.

Our documents give different answers for your case:

- Battery warranty is 12 months from purchase with an 80% capacity threshold. [zephyr_faq.md, "Is the battery covered under warranty?"] [zephyr_faq.md, "Is the battery covered under warranty?"]

- Battery warranty is reduced to 6 months from purchase with a 70% capacity threshold. [warranty_circular_2025.md, "2. Revised battery coverage"] [warranty_circular_2025.md, "2. Revised battery coverage"]

What decides it: **purchase date**.

I've passed your case to a Zephyr support specialist (ticket T-1203-JNRO). They'll follow up with you.

**Update from Priya (Tier-2 support):** It depends on when you bought it. Bought before 1 March 2025: the battery is covered for 12 months (Warranty Policy ZW-2024). Bought on or after 1 March 2025: coverage is 6 months (Circular ZC-2025-01). Please reply with your proof of purchase and we will open the right claim.

## Last review

- verdict: `escalate`
- missing_citation: Missing citation for the statement that warranty coverage depends on purchase date.
- missing_citation: Missing citation for the instruction to start a warranty claim if within applicable period.
- escalation: {'reason': 'conflict', 'detail': 'battery warranty length and defect threshold'}

## Evidence retrieved

- `zephyr_faq.md#is-the-battery-covered-under-warranty` (zephyr_faq.md, Is the battery covered under warranty?, dated 2024-01-20, score 0.786)
- `warranty_circular_2025.md#2-revised-battery-coverage` (warranty_circular_2025.md, 2. Revised battery coverage, dated 2025-03-01, score 0.785)
- `warranty_policy_2024.pdf#p2` (warranty_policy_2024.pdf, p.2, dated 2024-01-01, score 0.737)
- `warranty_circular_2025.md#1-summary-of-change` (warranty_circular_2025.md, 1. Summary of change, dated 2025-03-01, score 0.748)
- `zephyr_faq.md#how-do-i-make-a-warranty-claim` (zephyr_faq.md, How do I make a warranty claim?, dated 2024-01-20, score 0.699)
- `zephyr_faq.md#how-long-does-the-zephyr-s3-run-on-a-full-charge` (zephyr_faq.md, How long does the Zephyr S3 run on a full charge?, dated 2024-01-20, score 0.665)
- `warranty_circular_2025.md#4-optional-battery-care-plan` (warranty_circular_2025.md, 4. Optional battery care plan, dated 2025-03-01, score 0.701)
- `warranty_circular_2025.md#overview` (warranty_circular_2025.md, Overview, dated 2025-03-01, score 0.739)
