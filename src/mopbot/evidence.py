"""Shared helpers for the evidence pool the agents pass between each other.

Chunks travel through the graph state as plain dicts (so checkpoints stay JSON),
and are turned back into RetrievedChunk objects for the citation checker.
"""

import re
from dataclasses import asdict

from mopbot.citations import CITATION_BLOCK_RE, CITATION_RE
from mopbot.rag.index import RetrievedChunk, build_index, get_collection, retrieve


def ensure_index() -> None:
    """Build the Chroma index on first use."""
    if get_collection().count() == 0:
        build_index()


def known_ids() -> set[str]:
    return set(get_collection().get(include=[])["ids"])


def search(queries: list[str], k: int = 5, pool: list[dict] | None = None,
           limit: int | None = None) -> list[dict]:
    """Retrieve for several queries and merge into one pool, de-duplicated by chunk_id.

    Results are interleaved round-robin across queries, so `limit` keeps the
    best hits of every query rather than all hits of the first one.
    """
    pool = list(pool or [])
    seen = {c["chunk_id"] for c in pool}
    per_query = [retrieve(q, k=k) for q in queries]
    for rank in range(k):
        for hits in per_query:
            if rank < len(hits) and hits[rank].chunk_id not in seen:
                if limit is not None and len(pool) >= limit:
                    return pool
                seen.add(hits[rank].chunk_id)
                pool.append(asdict(hits[rank]))
    return pool


def to_chunks(pool: list[dict]) -> list[RetrievedChunk]:
    return [RetrievedChunk(**c) for c in pool]


def citation_label(c: dict) -> str:
    return RetrievedChunk(**c).citation


def format_for_prompt(pool: list[dict]) -> str:
    """The passages exactly as an agent sees them."""
    return "\n\n".join(
        f"chunk_id: {c['chunk_id']}\nsource: {citation_label(c)} (document dated {c['doc_date']})\n{c['text']}"
        for c in pool
    )


def render(answer: str, pool: list[dict]) -> str:
    """Turn [[chunk_id | "quote"]] into a readable [source, p.N] citation for the customer."""
    by_id = {c["chunk_id"]: c for c in pool}

    def repl(m):
        cm = CITATION_RE.match(m.group(1))
        cid = cm["chunk_id"] if cm else m.group(1).split("|")[0].strip()
        return f"[{citation_label(by_id[cid])}]" if cid in by_id else f"[{cid}]"

    return CITATION_BLOCK_RE.sub(repl, answer)


def cited_ids(answer: str) -> list[str]:
    ids = []
    for block in CITATION_BLOCK_RE.findall(answer):
        m = CITATION_RE.match(block)
        if m and m["chunk_id"] not in ids:
            ids.append(m["chunk_id"])
    return ids


def uncited_sentences(answer: str, min_words: int = 6) -> list[str]:
    """Factual-looking sentences that carry no [[...]] citation."""
    text = re.sub(r"\s*\[\[.*?\]\]", " CITE", answer, flags=re.DOTALL)
    out = []
    # Don't split between a sentence and the citation right after it: "... 2025. [[...]]"
    for s in re.split(r"(?<=[.!])\s+(?!CITE)|\n+", text):
        s = s.strip(" -*")
        if len(s.split()) >= min_words and "CITE" not in s and not s.endswith("?"):
            out.append(s)
    return out
