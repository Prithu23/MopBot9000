"""Load the sample documents and split them into citable chunks."""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

# One date per document. The newer date wins when two documents conflict.
DOC_DATES = {
    "zephyr_s3_manual.pdf": "2024-01-10",
    "zephyr_faq.md": "2024-01-20",
    "warranty_policy_2024.pdf": "2024-01-01",
    "warranty_circular_2025.md": "2025-03-01",
}


@dataclass
class Chunk:
    chunk_id: str
    text: str
    source: str
    doc_date: str
    page: int | None = None      # PDFs
    section: str | None = None   # Markdown

    def metadata(self) -> dict:
        """Metadata for Chroma, which rejects None values, so missing keys are left out."""
        meta = {"source": self.source, "doc_date": self.doc_date}
        if self.page is not None:
            meta["page"] = self.page
        if self.section is not None:
            meta["section"] = self.section
        return meta


def doc_date_for(path: Path) -> str:
    try:
        return DOC_DATES[path.name]
    except KeyError:
        raise ValueError(f"No doc_date for {path.name}. Add it to DOC_DATES.") from None

# Matches the repeated header line, e.g. "Zephyr S3 User Manual - ZM-S3-2024-01 Page 3"
HEADER_RE = re.compile(r"^.*\bPage \d+\s*$")


def load_pdf(path) -> list[Chunk]:
    """One chunk per page."""
    path = Path(path)
    reader = PdfReader(path)
    title = (reader.metadata.title if reader.metadata else None) or path.stem
    date = doc_date_for(path)

    chunks = []
    for page_num, page in enumerate(reader.pages, start=1):
        lines = (page.extract_text() or "").splitlines()
        if lines and HEADER_RE.match(lines[0]):
            lines = lines[1:]                      # drop "... Page N"
        body = "\n".join(lines).strip()
        if not body:
            continue
        chunks.append(Chunk(
            chunk_id=f"{path.name}#p{page_num}",
            text=body if title.startswith(body.split("\n", 1)[0]) else f"{title}\n\n{body}",  # title gives context
            source=path.name,
            doc_date=date,
            page=page_num,
        ))
    return chunks

def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def load_markdown(path) -> list[Chunk]:
    """One chunk per `##` section. Text before the first `##` (title, dates) is its own chunk."""
    path = Path(path)
    raw = path.read_text(encoding="utf-8")
    date = doc_date_for(path)

    parts = re.split(r"^## ", raw, flags=re.M)     # parts[0] is the preamble
    title_match = re.match(r"#\s+(.+)", parts[0])
    title = title_match.group(1).strip() if title_match else path.stem

    sections = [(title, parts[0].strip())]
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        sections.append((heading.strip(), f"{heading.strip()}\n{body.strip()}"))

    chunks, seen = [], Counter()
    for heading, body in sections:
        if not body:
            continue
        slug = _slug(heading)
        seen[slug] += 1
        if seen[slug] > 1:                          # keep chunk_ids unique
            slug = f"{slug}-{seen[slug]}"
        text = body if body.startswith("# ") else f"{title}\n\n{body}"
        chunks.append(Chunk(
            chunk_id=f"{path.name}#{slug}",
            text=text,
            source=path.name,
            doc_date=date,
            section=heading,
        ))
    return chunks


def load_all(data_dir="data") -> list[Chunk]:
    data_dir = Path(data_dir)
    chunks = []
    for path in sorted(data_dir.iterdir()):
        if path.suffix == ".pdf":
            chunks += load_pdf(path)
        elif path.suffix == ".md":
            chunks += load_markdown(path)
    ids = [c.chunk_id for c in chunks]
    dupes = [i for i, n in Counter(ids).items() if n > 1]
    assert not dupes, f"duplicate chunk_ids: {dupes}"
    return chunks


if __name__ == "__main__":
    for c in load_all():
        print(f"--- {c.chunk_id}  {c.metadata()}")
        print(c.text[:300].replace("\n", " | "))
        print()

def slugify(text: str) -> str:
    """'2. Revised battery coverage' -> '2-revised-battery-coverage'"""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_markdown(path) -> list[Chunk]:
    """One chunk per '## ' section. Text before the first ## becomes 'Overview'."""
    path = Path(path)
    date = doc_date_for(path)
    title = path.stem

    sections = []
    heading, lines = "Overview", []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            sections.append((heading, lines))      # close the previous section
            heading, lines = line[3:].strip(), []
        else:
            lines.append(line)
    sections.append((heading, lines))              # close the last one

    chunks = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        chunks.append(Chunk(
            chunk_id=f"{path.name}#{slugify(heading)}",
            text=f"{title} — {heading}\n\n{body}",
            source=path.name,
            doc_date=date,
            section=heading,
        ))
    return chunks
LOADERS = {".pdf": load_pdf, ".md": load_markdown}


def load_documents(data_dir="data") -> list[Chunk]:
    """Load every supported file in data_dir."""
    chunks = []
    for path in sorted(Path(data_dir).iterdir()):
        loader = LOADERS.get(path.suffix.lower())
        if loader:
            chunks.extend(loader(path))

    counts = Counter(c.chunk_id for c in chunks)
    dupes = [cid for cid, n in counts.items() if n > 1]
    if dupes:
        raise ValueError(f"Duplicate chunk ids: {dupes}")
    return chunks


if __name__ == "__main__":
    chunks = load_documents()
    for c in chunks:
        print(f"{c.chunk_id:<70} {len(c.text.split()):>4} words  {c.metadata()}")
    print()
    print(Counter(c.source for c in chunks))