# MopBot9000

A multi-agent support assistant for the Zephyr S3 robot vacuum. It answers from product documents with citations, a reviewer agent corrects unsupported answers, and unclear cases go to a human.

Built with LangGraph, Groq, Chroma and Streamlit.

## Agents

- **Triage Agent:** reads the message and extracts the issue, error code and purchase date.
- **Troubleshooting Agent:** finds the relevant document passages and writes a cited answer.
- **Policy Reviewer:** checks the answer. It approves it, sends it back for correction, or escalates it to a human.

```mermaid
flowchart LR
    A[Customer] --> T[Triage] --> S[Troubleshooting] --> R{Reviewer}
    R -- approve --> OK[Answer]
    R -- correct --> S
    R -- escalate --> H[Human review]
```

## RAG

The documents in `data/` (manual, FAQ, warranty policy, 2025 circular) are split by page or section and stored in Chroma. Every answer cites its source, for example `[zephyr_s3_manual.pdf, p.6]`. The citations are checked in code.

## Run locally

```
pip install -r requirements.txt
pip install -e .
cp .env.example .env      # add your GROQ_API_KEY
streamlit run app/streamlit_app.py
```

## Configuration

Settings go in `.env`. Never commit this file.

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | required | Groq API key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | LLM model |
| `MAX_CORRECTIONS` | `2` | Reviewer correction rounds before escalating to a human |
| `LLM_TIMEOUT` | `60` | Seconds per LLM call |
| `MOPBOT_PORT` | `8501` | Port for Docker |

## Deployment (Docker)

```
cp .env.example .env      # add your GROQ_API_KEY
docker compose up --build
```

Then open http://localhost:8501.

- The embedding model and the document index are built into the image.
- The API key is read from `.env` at run time and is never stored in the image.
- Tickets waiting for a human are kept in a Docker volume, so they survive restarts.

## Demo

`python scripts/run_demo.py` runs five example cases. It saves the results to `docs/evidence/`, along with screenshots of:
- a corrected answer
- an escalation
- a human resolution

## Tests

```
pytest -m "not llm"
```
