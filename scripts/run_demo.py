"""Run the demo scenarios end to end against Groq and save the evidence.

    python scripts/run_demo.py            # all scenarios
    python scripts/run_demo.py 2 3        # only scenarios 2 and 3

Writes docs/evidence/scenario_N.md (readable) and scenario_N.json (full state).
Escalated tickets are resolved with a scripted human decision so the whole
human-in-the-loop path is recorded.
"""

import json
import os
import sys
from pathlib import Path

from mopbot import service
from mopbot.llm import DEFAULT_MODEL

OUT = Path(__file__).resolve().parents[1] / "docs" / "evidence"

SCENARIOS = {
    1: {"title": "Documented fix, answered with citations",
        "message": "My Zephyr S3 shows error E02 and the main brush won't spin. What do I do?",
        "expect": "approve, possibly after a citation correction"},
    2: {"title": "Unsupported replacement promise is corrected",
        "message": "I bought my Zephyr S3 on 10 April 2025. The battery died at month 8. "
                   "Send me a new battery for free.",
        "inject_fault": True,
        "expect": "correct, then approve: no free battery, the 2025 circular gives 6 months"},
    3: {"title": "No documented solution, escalated",
        "message": "My Zephyr S3 shows error E09 and won't leave the dock.",
        "expect": "escalate (missing evidence)",
        "human": "E09 is a dock-communication fault in the new firmware, not yet in the manual. "
                 "Please update to firmware 3.2 from the app; if it persists we will arrange a repair."},
    4: {"title": "Contradicting documents, unknown purchase date, escalated",
        "message": "My S3 battery barely lasts 20 minutes now. Is the battery still covered by the warranty?",
        "expect": "escalate (conflict: 12 months vs 6 months depends on purchase date)",
        "human": "It depends on when you bought it. Bought before 1 March 2025: the battery is covered for "
                 "12 months (Warranty Policy ZW-2024). Bought on or after 1 March 2025: coverage is 6 months "
                 "(Circular ZC-2025-01). Please reply "
                 "with your proof of purchase and we will open the right claim."},
    5: {"title": "Newer circular beats the stale FAQ",
        "message": "I bought my Zephyr S3 on 10 April 2025. Is my battery covered for 12 months?",
        "expect": "approve: 6 months per the circular, not 12 per the FAQ"},
}


def as_markdown(n: int, sc: dict, s: dict) -> str:
    md = [f"# Scenario {n}: {sc['title']}", "",
          f"**Customer:** {sc['message']}", "",
          f"**Expected:** {sc['expect']}  ", f"**Status:** `{s.get('status')}`  ",
          f"**Ticket:** {s.get('ticket_id')}  ",
          f"**Fault injected:** {bool(sc.get('inject_fault'))}  ",
          f"**Model:** {os.getenv('GROQ_MODEL') or DEFAULT_MODEL}", "",
          "## Agent trace", ""]
    for i, t in enumerate(s.get("trace", []), 1):
        md.append(f"{i}. **{t['agent']}** {t['action']}" + (f": {t['summary']}" if t.get("summary") else ""))
        if t.get("feedback"):
            md.append(f"   - reviewer feedback it received: {t['feedback']}")
    md += ["", "## Final reply to the customer", "", s.get("final_answer", ""), ""]
    rv = s.get("review") or {}
    md += ["## Last review", "", f"- verdict: `{rv.get('verdict')}`"]
    for i in rv.get("issues", []) + rv.get("rule_issues", []):
        md.append(f"- {i['type']}: {i['detail']}")
    if s.get("escalation"):
        md.append(f"- escalation: {s['escalation']}")
    md += ["", "## Evidence retrieved", ""]
    for c in s.get("evidence", []):
        where = f"p.{c['page']}" if c.get("page") else c.get("section")
        md.append(f"- `{c['chunk_id']}` ({c['source']}, {where}, dated {c['doc_date']}, score {c['score']})")
    return "\n".join(md) + "\n"


def main(which: list[int]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for n in which:
        sc = SCENARIOS[n]
        print(f"\n=== Scenario {n}: {sc['title']}")
        s = service.ask(sc["message"], inject_fault=sc.get("inject_fault", False))
        if s.get("status") == "escalated" and sc.get("human"):
            s = service.resolve(s["ticket_id"], sc["human"], reviewer="Priya (Tier-2 support)")
        for t in s["trace"]:
            print(f"  - {t['agent']}: {t['action']}  {t.get('summary', '')[:160]}")
        print(f"  status={s['status']}")
        (OUT / f"scenario_{n}.md").write_text(as_markdown(n, sc, s))
        (OUT / f"scenario_{n}.json").write_text(json.dumps(s, indent=2, default=str))


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or sorted(SCENARIOS))
