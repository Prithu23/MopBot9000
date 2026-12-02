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
