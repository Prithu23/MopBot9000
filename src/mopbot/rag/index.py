"""Chroma vector index over the document chunks, plus retrieve()."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

from mopbot.rag.loader import load_documents

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
# bge expects this prefix on queries only, never on documents.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
COLLECTION = "zephyr_docs"

# index.py -> rag -> mopbot -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
CHROMA_DIR = PROJECT_ROOT / "chroma_db"


@lru_cache(maxsize=1)
def get_embedder() -> SentenceTransformer:
    """Load the embedding model once (downloads ~130 MB on first use)."""
    return SentenceTransformer(EMBED_MODEL)


def get_client():
    return chromadb.PersistentClient(
        path=str(CHROMA_DIR),
        settings=Settings(anonymized_telemetry=False),
    )


def get_collection():
    # cosine distance: compares direction of vectors, the standard for text embeddings
    return get_client().get_or_create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"}
    )
"""Chroma vector index over the document chunks, plus retrieve()."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

from mopbot.rag.loader import load_documents

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
# bge expects this prefix on queries only, never on documents.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
COLLECTION = "zephyr_docs"

# index.py -> rag -> mopbot -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
CHROMA_DIR = PROJECT_ROOT / "chroma_db"


@lru_cache(maxsize=1)
def get_embedder() -> SentenceTransformer:
    """Load the embedding model once (downloads ~130 MB on first use)."""
    return SentenceTransformer(EMBED_MODEL)


def get_client():
    return chromadb.PersistentClient(
        path=str(CHROMA_DIR),
        settings=Settings(anonymized_telemetry=False),
    )


def get_collection():
    # cosine distance: compares direction of vectors, the standard for text embeddings
    return get_client().get_or_create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"}
    )
def build_index(data_dir=PROJECT_ROOT / "data") -> int:
    """(Re)build the index from scratch. Returns the number of chunks indexed."""
    chunks = load_documents(data_dir)

    client = get_client()
    try:
        client.delete_collection(COLLECTION)   # start clean
    except Exception:
        pass                                   # didn't exist yet: fine

    collection = get_collection()
    embeddings = get_embedder().encode(
        [c.text for c in chunks], normalize_embeddings=True
    )
    collection.add(
        ids=[c.chunk_id for c in chunks],
        documents=[c.text for c in chunks],
        metadatas=[c.metadata() for c in chunks],
        embeddings=embeddings.tolist(),
    )
    return len(chunks)
@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    source: str
    doc_date: str
    score: float                 # cosine similarity: higher = more relevant
    page: int | None = None
    section: str | None = None

    @property
    def citation(self) -> str:
        """Human-readable location, e.g. 'zephyr_s3_manual.pdf, p.6'."""
        where = f"p.{self.page}" if self.page is not None else f'"{self.section}"'
        return f"{self.source}, {where}"


def retrieve(query: str, k: int = 5) -> list[RetrievedChunk]:
    """Return the k most relevant chunks for a query, with citation info."""
    collection = get_collection()
    if collection.count() == 0:
        raise RuntimeError("Index is empty. Run build_index() first.")

    query_vec = get_embedder().encode(QUERY_PREFIX + query, normalize_embeddings=True)
    res = collection.query(
        query_embeddings=[query_vec.tolist()],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    results = []
    for cid, text, meta, dist in zip(
        res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        results.append(RetrievedChunk(
            chunk_id=cid,
            text=text,
            source=meta["source"],
            doc_date=meta["doc_date"],
            score=round(1 - dist, 3),
            page=meta.get("page"),        # .get(): Markdown chunks have no page
            section=meta.get("section"),
        ))
    return results
if __name__ == "__main__":
    print("Indexed", build_index(), "chunks")
    for q in [
        "What does error E04 mean?",
        "How long is the battery covered by warranty?",
        "Can I wash the HEPA filter?",
        "What colours does the S3 come in?",
    ]:
        print(f"\nQ: {q}")
        for r in retrieve(q, k=4):
            print(f"  {r.score:.3f}  {r.citation}")