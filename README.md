# MopBot9000

A customer-support assistant for the fictional **Zephyr S3** robot vacuum and mop. It answers questions from the product documents and cites its sources. When two documents disagree, it prefers the newer one.

This is a college Agentic AI project. The stack is LangGraph, Groq (via `langchain-groq`), Chroma and local `sentence-transformers` embeddings.

## What is built

| Part | File | What it does |
|---|---|---|
| Sample documents | `data/` | The manual, FAQ, 2024 warranty and 2025 circular, with a planted battery-coverage contradiction |
| Loader | `src/mopbot/rag/loader.py` | Reads PDFs page by page and Markdown section by section. Each chunk has `source`, `page` or `section`, `doc_date` and a unique `chunk_id` |
| Index and `retrieve()` | `src/mopbot/rag/index.py` | Embeds chunks locally into Chroma (`chroma_db/`). `retrieve(query, k)` returns chunks with citation info and a score |
| Citation checker | `src/mopbot/citations.py` | Plain Python (no LLM). Rejects citations that don't exist, weren't retrieved, or quote text that isn't in the chunk |
| LLM | `src/mopbot/llm.py` | `get_llm()`: the shared Groq chat model |
| Triage Agent | `src/mopbot/agents/triage.py` | Classifies a customer message into a `TriageResult`. Missing facts come back as `None` |
| Tests | `tests/` | Retrieval, citation and triage tests, based on `tests/expected_answers.md` |

## How it works

```
customer message
      |
      v
 Triage Agent  --> issue_type, model, error_code, purchase_date, customer_request
      |
      v
 retrieve(query, k)  --> top-k chunks, each with chunk_id, source, page/section, doc_date, score
      |
      v
 LLM writes an answer using [[chunk_id | "verbatim quote"]] citations      (answer step: still to be built)
      |
      v
 check_citations(answer, retrieved)  --> errors (reject) and warnings (possibly stale source)
```

**Chunks and citations.** Every chunk has an ID such as `zephyr_s3_manual.pdf#p6` or `warranty_circular_2025.md#2-revised-battery-coverage`. The ID is what an answer cites, and `retrieve()` returns the same IDs. The citation checker can therefore match them exactly.

**Citation format.** Answers must cite like this: `[[chunk_id | "short verbatim quote"]]`. The checker reports these problems:

| Problem | Check |
|---|---|
| Not in the format | `malformed` |
| No citation at all | `missing` |
| Chunk ID doesn't exist | `unknown_source` |
| Real chunk, but not retrieved for this question | `not_retrieved` |
| Quote under 3 words | `quote_too_short` |
| Quote not in the chunk (a paraphrase counts) | `quote_not_found` |
| Cites an older document when a newer one covers the same topic | `possibly_stale` (warning only) |

Quote matching ignores case, Markdown bold and line breaks, but not wording.

**The planted contradiction.** The 2024 policy gives the battery 12 months. The 2025 circular, effective 1 March 2025, cuts it to 6 months. The FAQ still says 12 months, so it is stale. The right answer depends on the purchase date. `tests/expected_answers.md` lists the questions and expected answers.

**Triage.** `with_structured_output(TriageResult)` makes the LLM fill a Pydantic model. Validators normalise error codes (`e3` becomes `E03`) and turn bad dates into `None`. A wrong purchase date would give a wrong warranty answer, so "unknown" is safer.

## Setup

Requires Python 3.10 or newer.

```
python -m venv venv
venv\Scripts\activate           # PowerShell: venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
copy .env.example .env
```

Then open `.env` and set `GROQ_API_KEY` (get a key at https://console.groq.com/keys). Optionally set `GROQ_MODEL` to override the default model.

`pip install -e .` makes `mopbot` importable from any folder, so you don't need `PYTHONPATH`.

The first run downloads the embedding model `BAAI/bge-small-en-v1.5` (about 130 MB).

## Run it

Run these from the project root with the venv active.

```
python -m mopbot.rag.loader     # print every chunk and its metadata
python -m mopbot.rag.index      # build the index and run 4 sample queries
```

Use it from Python:

```python
from mopbot.rag.index import build_index, retrieve
from mopbot.citations import check_citations
from mopbot.agents.triage import triage

build_index()                                    # once, or after editing data/
chunks = retrieve("How long is the battery covered by warranty?", k=5)
for c in chunks:
    print(c.score, c.citation, c.chunk_id)

print(triage("I bought my S3 on 12 April 2025 and the battery died"))   # needs GROQ_API_KEY

answer = 'Six months [[warranty_circular_2025.md#2-revised-battery-coverage | "reduced from 12 months to 6 months"]].'
report = check_citations(answer, chunks)
print(report.ok, report.errors, report.warnings)
```

## Test it

```
pytest -m "not llm"     # fast: no API calls (about a minute, mostly loading the embedding model)
pytest -m llm           # triage tests that call Groq (needs GROQ_API_KEY and internet)
pytest                  # everything
```

Expected: 44 pass and 1 is an expected failure (`xfail`) without the LLM tests. With them, 49 pass and 1 xfail.

The `xfail` test records a known weakness: warranty policy page 1 mixes three sections, so questions like "What capacity makes a battery defective?" rank it low. Splitting PDF pages by numbered section would fix it. Because the test is `strict`, pytest will tell you once it passes so you can remove the marker.

## For teammates

- **Citation format:** the answer-writing prompt must ask for exactly `[[chunk_id | "verbatim quote"]]`, or every answer is flagged as malformed.
- **Shared state keys:** `triage_node` reads `state["customer_message"]` and writes `state["triage"]`. Rename them if the team's graph state differs.
- **Unanswerable questions:** a score threshold can't detect them. Unanswerable queries score about as high as real ones, so the answer step must say "not in the documents" itself.
- **Warranty dates:** triage turns "last March" into the 1st of that month. This matters near the 1 March 2025 cutoff.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'mopbot'` | Run `pip install -e .` with the venv active. As a one-off, `set PYTHONPATH=src` (cmd) or `$env:PYTHONPATH="src"` (PowerShell) also works. |
| `RuntimeError: GROQ_API_KEY is not set` | Copy `.env.example` to `.env` and add your key. The `llm` tests skip themselves when it's missing. |
| `Index is empty. Run build_index() first.` | Run `python -m mopbot.rag.index`, or call `build_index()`. Do this again after editing anything in `data/`. |
| Groq says the model is retired | Set `GROQ_MODEL` in `.env` to a current model from console.groq.com/docs/models. |
| First run is slow | The embedding model downloads once (about 130 MB), then it's cached. |

## Editing the sample documents

The PDFs were generated with `reportlab`, which isn't a project dependency. You can edit them in Word or Google Docs and export to PDF instead. Afterwards:

1. Keep the section order and one topic per page. Citations such as "manual p.6" depend on it.
2. Update `DOC_DATES` in `src/mopbot/rag/loader.py` if you add a file or change a date.
3. Update the page numbers and expected answers in `tests/expected_answers.md` and `tests/test_retrieval.py`.
4. Rebuild the index with `python -m mopbot.rag.index`.

## Status and next steps

Done: sample documents, loader, Chroma index and `retrieve()`, citation checker, Triage Agent, tests.

To do:
- The answer step: an LLM prompt that writes answers from the retrieved chunks using the citation format, then runs `check_citations` and retries or refuses when it fails.
- The LangGraph graph that connects triage, retrieval, answering and checking, using the team's shared state.
- Split PDF pages by numbered section so the strict `xfail` retrieval test can be removed.

## Project layout

```
data/                   sample documents (PDF and Markdown)
src/mopbot/
  llm.py                get_llm()
  citations.py          citation checker
  agents/triage.py      Triage Agent
  rag/loader.py         load and chunk documents
  rag/index.py          Chroma index and retrieve()
tests/                  pytest tests and expected_answers.md
chroma_db/              generated index (rebuilt by build_index())
```

---

# Part 2: agents, workflow, app and deployment

## Agent roles

| Agent | File | Role | Hands off to |
|---|---|---|---|
| Triage Agent | `src/mopbot/agents/triage.py` | Classifies the message and extracts `issue_type`, `error_code` and `purchase_date` (null if not stated) | Troubleshooting Agent |
| Troubleshooting Agent | `src/mopbot/agents/troubleshooter.py` | Retrieves passages from the manual, FAQ and warranty documents, then drafts a reply where every fact carries a `[[chunk_id \| "verbatim quote"]]` citation. Reports `can_answer`, `remedy`, `gaps` and `conflicts` | Policy Reviewer |
| Policy Reviewer | `src/mopbot/agents/reviewer.py` | Checks the draft before the customer sees it, then approves it, sends it back with guidance, or escalates it | Customer, Troubleshooting Agent, or a human |
| Human reviewer | Escalation queue in the app | Resolves escalated tickets. The workflow pauses (`interrupt`) until they answer | Customer |

The Policy Reviewer checks in two layers, and the stricter result wins:

1. **Plain code (no LLM):**
   - the citation checker (`citations.py`)
   - an `overpromise` rule: a repair, replacement or refund offered without citing the warranty policy or circular, or an uncited sentence that promises something free, a refund or "we will ship/send"
   - stale-source warnings, but only when the newer document is a warranty document
2. **LLM review:**
   - It fetches the warranty terms itself rather than trusting the drafter's evidence.
   - It checks the draft against today's date, the customer's purchase date and the months since purchase.

## Workflow

```mermaid
flowchart TD
    A[Customer message] --> T[Triage Agent<br/>issue type, error code, purchase date]
    T --> S[Troubleshooting Agent<br/>retrieve passages + draft cited answer]
    S --> R{Policy Reviewer<br/>code rules + LLM review}
    R -- approve --> OK[Send answer<br/>citations shown as source, page/section]
    R -- correct: guidance --> S
    R -- "escalate: missing evidence,<br/>conflict, agent error,<br/>or still wrong after 2 corrections" --> E[Holding reply + ticket]
    E --> H[[Human review<br/>LangGraph interrupt]]
    H --> DONE[Answer updated with the human's resolution]
```

- **Graph:** `src/mopbot/graph.py`. Shared state is `SupportState`.
- **Trace:** every node appends a `trace` entry: which agent did what, and with what output.
- **Checkpoints:** saved in `storage/checkpoints.sqlite`, so escalated tickets survive a restart until a human resolves them.
- **Failures:** if any agent's LLM call fails, the ticket escalates with reason `agent_error`. An unchecked answer is never sent.

### When it escalates instead of answering

| Reason | Example |
|---|---|
| `missing_evidence` | Error E09 isn't in any document. "Contact support" doesn't count as a fix |
| `conflict` | "Is my battery covered?" with no purchase date. The 2024 policy gives 12 months and the 2025 circular 6 months for purchases from 1 March 2025 |
| `unresolved_after_corrections` | The reviewer still rejects the draft after `MAX_CORRECTIONS` (default 2) rounds |
| `agent_error` | A Groq call failed or timed out |

## Run the app

```
pip install -r requirements.txt
pip install -e .
streamlit run app/streamlit_app.py
```

The app has three tabs:
- **Support chat:** includes the demo scenarios and a fault-injection switch.
- **Escalation queue:** a human resolves tickets here.
- **History:** shows each ticket with its full agent trace and evidence.

## Demo scenarios and evidence

```
python scripts/run_demo.py          # all five; or e.g. python scripts/run_demo.py 2 3
```

The script writes `docs/evidence/scenario_N.md` (readable trace, final reply, review, evidence) and `scenario_N.json` (full state).

| # | Customer says | What should happen |
|---|---|---|
| 1 | Error E02, brush won't spin | Approved, sometimes after one citation correction. Steps cited to manual p.6 and the FAQ |
| 2 | Bought 10 Apr 2025, battery died at month 8, wants a free battery (fault injection on) | Reviewer flags the free-replacement `overpromise`, the drafter corrects it, then approved: 6 months per the 2025 circular, so not covered |
| 3 | Error E09 | `missing_evidence` escalation, then a human resolves it |
| 4 | Is my battery covered? (no purchase date) | `conflict` escalation: 12 vs 6 months depends on the purchase date. A human resolves it |
| 5 | Bought 10 Apr 2025, covered for 12 months? | Approved: 6 months per the circular, not the stale FAQ |

**Fault injection** appends a free-replacement promise to the first draft, so the correction path can be shown on demand.

### Screenshots (app running in Docker)

| | |
|---|---|
| Reviewer catches the injected free-replacement `overpromise` (scenario 2) | ![correction](docs/evidence/ui_scenario2_correction.png) |
| Conflicting documents and no purchase date: escalated (scenario 4) | ![conflict](docs/evidence/ui_scenario4_conflict_escalation.png) |
| Escalation queue: a specialist writes the resolution | ![queue](docs/evidence/ui_escalation_queue.png) |
| The customer's reply after the human resolution (scenario 3) | ![resolved](docs/evidence/ui_scenario3_resolved_by_human.png) |

## Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | (required) | Groq key. Never commit it |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model |
| `LLM_TIMEOUT` | `60` | Seconds per LLM request |
| `MAX_CORRECTIONS` | `2` | Reviewer correction rounds before escalating |
| `STORAGE_DIR` | `storage/` | Tickets and LangGraph checkpoints |
| `MOPBOT_PORT` | `8501` | Host port for Docker |

**Groq free tier:**
- The limits are 8,000 tokens per minute and 200,000 per day per model.
- Rate-limit errors are retried after the wait time Groq gives.
- A full demo run uses about 60–80k tokens.

## Deploy with Docker

```
cp .env.example .env               # add GROQ_API_KEY
docker compose up --build          # http://localhost:8501
MOPBOT_PORT=8502 docker compose up --build    # if 8501 is taken
```

- **Image:**
  - Python 3.13 slim with CPU-only PyTorch.
  - The embedding model and Chroma index are built into the image, so no download is needed at start-up.
  - The app runs as a non-root user and has a health check.
- **Key:** it comes from `.env` at run time and is never copied into the image (`.dockerignore`).
- **Tickets and checkpoints:** kept in the `mopbot-storage` volume.

## Part 2 files

```
src/mopbot/agents/troubleshooter.py   Troubleshooting Agent
src/mopbot/agents/reviewer.py         Policy Reviewer
src/mopbot/graph.py                   LangGraph workflow (state, nodes, routing, human interrupt)
src/mopbot/service.py                 ask / resolve / tickets API used by the app and demo
src/mopbot/evidence.py                retrieval pool, prompt formatting, citation rendering
src/mopbot/structured.py              structured LLM calls with timeout, rate-limit backoff and fallbacks
app/streamlit_app.py                  web app
scripts/run_demo.py                   demo scenarios -> docs/evidence/
tests/test_workflow.py                agent rules and graph routing (no API calls)
Dockerfile, docker-compose.yml, .dockerignore
```
