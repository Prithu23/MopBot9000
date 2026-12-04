# Scenario 2: Unsupported replacement promise is corrected

**Customer:** I bought my Zephyr S3 on 10 April 2025. The battery died at month 8. Send me a new battery for free.

**Expected:** correct, then approve: no free battery, the 2025 circular gives 6 months  
**Status:** `answered`  
**Ticket:** T-1203-85LG  
**Fault injected:** True  
**Model:** openai/gpt-oss-120b

## Agent trace

1. **Triage Agent** classified the message: issue=warranty, error_code=None, purchase_date=2025-04-10
2. **Troubleshooting Agent** drafted an answer: can_answer=True, remedy=replacement, 8 passages, FAULT INJECTED
3. **Policy Reviewer** correct: overpromise: Overpromise: The draft promises a free replacement battery with delivery within 3 days, but the warranty only provides coverage up to 6 months. No citation supports this promise.; wrong_citation: Wrong citation: The citation for the user manual is malformed and cannot be parsed.; missing_citation: Missing citation: The step‑by‑step DIY battery replacement instructions lack a citation. While not strictly required for next‑step advice, adding a citation improves compliance.; wrong_citation: malformed: Could not parse citation: [[zephyr_s3_manual.pdf#p3 | "Battery replacement. The ba
4. **Troubleshooting Agent** revised the answer (correction 1): can_answer=True, remedy=troubleshoot, 8 passages
   - reviewer feedback it received: 1. Remove the sentence that promises a free replacement battery and the 3‑day shipping claim. Replace it with a statement that the battery is out of warranty and the customer may purchase a new battery or consider the optional Battery Care Plan (cite the circular). 
2. Fix the user‑manual citation to a proper format, e.g., [[zephyr_s3_manual.pdf#p3 | "Battery replacement. The battery is user‑replaceable"]]. 
3. Add a citation for the DIY replacement steps, referencing the same manual page. 
4. Keep the rest of the response (explanation of warranty coverage, optional care plan, and contact instructions) as is, ensuring each claim about coverage is backed by the 2025 warranty circular citations.
5. **Policy Reviewer** correct: missing_citation: Sentence stating the battery is outside warranty period lacks citation.; missing_citation: Final step 'Reattach the cover and screws, then place the robot back on the dock.' lacks citation.
6. **Troubleshooting Agent** revised the answer (correction 2): can_answer=True, remedy=troubleshoot, 8 passages
   - reviewer feedback it received: Add a citation to the statement that the battery is outside the warranty period, referencing warranty_circular_2025.md#2-revised-battery-coverage (which defines the 6‑month battery warranty). Also add a citation to the final reattachment step, using the same manual source zephyr_s3_manual.pdf#p3 which describes the battery replacement procedure.
7. **Policy Reviewer** approve: no issues
8. **Workflow** sent the approved answer

## Final reply to the customer

The battery warranty for purchases on or after 1 March 2025 is limited to 6 months [warranty_circular_2025.md, "2. Revised battery coverage"].
Your battery failed after 8 months, which is beyond this period [warranty_circular_2025.md, "2. Revised battery coverage"].
Therefore a free replacement battery is not covered by the warranty [warranty_circular_2025.md, "2. Revised battery coverage"].
You can replace the battery yourself using a genuine Zephyr ZB-5200 pack [zephyr_s3_manual.pdf, p.3].
1. Power off the robot and flip it over [zephyr_s3_manual.pdf, p.3].
2. Remove the two screws on the battery cover [zephyr_s3_manual.pdf, p.3].
3. Disconnect the battery connector [zephyr_s3_manual.pdf, p.3].
4. Install a genuine Zephyr ZB-5200 battery pack [zephyr_s3_manual.pdf, p.3].
5. Reattach the battery cover and secure the screws [zephyr_s3_manual.pdf, p.3].
If you prefer a new battery from Zephyr, you can purchase a replacement from an authorized dealer.

## Last review

- verdict: `approve`

## Evidence retrieved

- `zephyr_faq.md#is-the-battery-covered-under-warranty` (zephyr_faq.md, Is the battery covered under warranty?, dated 2024-01-20, score 0.821)
- `warranty_circular_2025.md#2-revised-battery-coverage` (warranty_circular_2025.md, 2. Revised battery coverage, dated 2025-03-01, score 0.785)
- `warranty_policy_2024.pdf#p2` (warranty_policy_2024.pdf, p.2, dated 2024-01-01, score 0.737)
- `warranty_circular_2025.md#4-optional-battery-care-plan` (warranty_circular_2025.md, 4. Optional battery care plan, dated 2025-03-01, score 0.608)
- `warranty_circular_2025.md#1-summary-of-change` (warranty_circular_2025.md, 1. Summary of change, dated 2025-03-01, score 0.748)
- `zephyr_faq.md#how-do-i-make-a-warranty-claim` (zephyr_faq.md, How do I make a warranty claim?, dated 2024-01-20, score 0.699)
- `zephyr_s3_manual.pdf#p3` (zephyr_s3_manual.pdf, p.3, dated 2024-01-10, score 0.759)
- `zephyr_faq.md#can-i-replace-the-battery-myself` (zephyr_faq.md, Can I replace the battery myself?, dated 2024-01-20, score 0.603)
