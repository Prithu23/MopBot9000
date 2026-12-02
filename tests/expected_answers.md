# Expected answers (ground truth for retrieval and citation tests)

Document dates (used as `doc_date`):

| File | Date |
|---|---|
| zephyr_s3_manual.pdf | 2024-01-10 |
| zephyr_faq.md | 2024-01-20 |
| warranty_policy_2024.pdf | 2024-01-01 |
| warranty_circular_2025.md | 2025-03-01 (effective; issued 2025-02-15) |

Manual pages (7): 1 Specs · 2 Setup and operation · 3 Battery and charging · 4 Maintenance · 5 Troubleshooting · 6 Error codes · 7 Safety and support.
Warranty policy pages: 1 Periods and coverage · 2 Exclusions and claims.

## Retrieval questions

| # | Question | Answer | Must retrieve (source, page / section) |
|---|---|---|---|
| 1 | What does error E04 mean? | Cliff sensor error; wipe the four cliff sensors | manual p.6; FAQ has no E04 (manual only) |
| 2 | What does error E03 mean? | Battery temperature error; rest 30 min at room temperature | manual p.6 **and** FAQ "What should I do if the robot shows error E03?" |
| 3 | How long does the battery last in Max mode? | About 75 minutes | manual p.1 (specs) |
| 4 | Which Wi-Fi band does the S3 support? | 2.4 GHz only | manual p.1 or p.2 **and** FAQ "Which Wi-Fi networks..." |
| 5 | Can I wash the HEPA filter? | No; tap clean, replace every 3 months | manual p.4 **and** FAQ |
| 6 | How big a threshold can it climb? | 18 mm | manual p.1 |
| 7 | How often replace the main brush? | Every 12 months | manual p.4 |
| 8 | Robot won't connect to Wi-Fi? | Router set to 5 GHz; use 2.4 GHz | manual p.5 |
| 9 | How do I make a warranty claim? | Contact support within 30 days with proof of purchase and serial number | warranty_policy_2024 p.2 (FAQ also) |
| 10 | Can I replace the battery myself? | Yes, genuine ZB-5200 pack | manual p.3 **and** FAQ |
| 11 | Does the S3 work with Alexa or Google Assistant? | Not currently supported; planned for a later app update | FAQ "Does the robot work with voice assistants?" only |

## Contradiction questions (must retrieve BOTH warranty documents)

| # | Question | Correct answer | Notes |
|---|---|---|---|
| C1 | How long is the battery covered by warranty? | Depends on purchase date: 12 months (policy 2024) before 1 Mar 2025, 6 months (circular 2025) on or after | Must retrieve warranty_policy_2024 p.1 and warranty_circular_2025 section 2 |
| C2 | I bought my S3 on 10 April 2025. Is my battery covered at month 8? | No; 6 months applies, so coverage ended | The circular wins; cite it |
| C3 | I bought my S3 on 5 June 2024. Is my battery covered at month 8? | Yes; 12 months applies | Policy 2024 applies; the circular is not effective for this purchase |
| C4 | What capacity makes a battery "defective"? | 2024: more than 80% retained is not defective. 2025: 70% or more retained is not defective | Both documents |
| C5 | Can I extend the battery warranty? | Yes, with the Battery Care Plan bought within 30 days, giving 18 months total | circular section 4 |

**Stale-source trap:** the FAQ says the battery is covered for 12 months. For purchases on or after 2025-03-01 this is outdated. A correct answer should prefer the circular and not cite the FAQ as authoritative.

## Unanswerable questions (answer must be "not in the documents")

- What colours does the Zephyr S3 come in?
- What is the price of the Zephyr S3?
- Does the Zephyr S3 have a self-emptying dock?

## Citation checks (for Step 5)

- Real: `warranty_circular_2025.md`, section "2. Revised battery coverage", quote "reduced from 12 months to 6 months" must pass.
- Fake source: `zephyr_s3_manual.pdf` page 9 must be rejected (the manual has 7 pages).
- Fake quote: attributing "battery is covered for 24 months" to the 2024 policy must be rejected (text not in chunk).
- Not retrieved: citing a real chunk_id that was not in the retrieved list must be rejected.

## Triage samples (for Step 7)

| Customer message | issue_type | model | error_code | purchase_date |
|---|---|---|---|---|
| "My Zephyr S3 shows E03 and won't charge" | error / hardware | Zephyr S3 | E03 | None |
| "I bought my S3 on 12 April 2025, battery died. Is it covered?" | warranty | Zephyr S3 | None | 2025-04-12 |
| "My robot is making a weird noise" | general / hardware | None | None | None |
