"""Check that an answer's citations point at passages that were actually retrieved.

Citation format the answer must use (one per claim):

    [[chunk_id | "short verbatim quote from that chunk"]]

Plain code only: no LLM is involved in checking.
"""

import re
from dataclasses import dataclass, field

# Anything that looks like a citation attempt: [[ ... ]]
CITATION_BLOCK_RE = re.compile(r"\[\[(.*?)\]\]", re.DOTALL)
# A well-formed citation: chunk_id | "quote"
CITATION_RE = re.compile(r'^\s*(?P<chunk_id>[^|\s]+)\s*\|\s*"(?P<quote>[^"]+)"\s*$', re.DOTALL)

MIN_QUOTE_WORDS = 3


@dataclass
class Citation:
    chunk_id: str
    quote: str


@dataclass
class CitationIssue:
    kind: str            # e.g. "unknown_source", "not_retrieved", "quote_not_found"
    detail: str
    chunk_id: str | None = None


@dataclass
class CitationReport:
    citations: list[Citation] = field(default_factory=list)
    errors: list[CitationIssue] = field(default_factory=list)
    warnings: list[CitationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def normalize(text: str) -> str:
    """Make quote matching robust to formatting, not to wording.

    Lowercases, removes Markdown bold/italics markers, unifies dashes and
    curly quotes, and collapses all whitespace (PDF text breaks lines
    mid-sentence).
    """
    text = text.lower().replace("*", "").replace("_", " ")
    text = text.replace("—", "-").replace("–", "-")
    text = text.replace("‘", "'").replace("’", "'")
    text = text.replace("“", '"').replace("”", '"')
    return " ".join(text.split())


def parse_citations(answer: str) -> tuple[list[Citation], list[str]]:
    """Return (well-formed citations, raw text of malformed ones)."""
    citations, malformed = [], []
    for block in CITATION_BLOCK_RE.findall(answer):
        m = CITATION_RE.match(block)
        if m:
            citations.append(Citation(m["chunk_id"], m["quote"].strip()))
        else:
            malformed.append(block)
    return citations, malformed


def check_citations(answer: str, retrieved, known_ids: set[str] | None = None) -> CitationReport:
    """Check every citation in `answer` against the chunks retrieved for it.

    Args:
        answer: the LLM's answer text.
        retrieved: the chunks retrieve() returned for this question. Anything
            with .chunk_id, .text, .source and .doc_date works (RetrievedChunk or Chunk).
        known_ids: every chunk_id in the index. If given, citations to ids that
            don't exist at all are reported as "unknown_source".
    """
    citations, malformed = parse_citations(answer)
    report = CitationReport(citations=citations)
    by_id = {c.chunk_id: c for c in retrieved}

    for raw in malformed:
        report.errors.append(CitationIssue("malformed", f"Could not parse citation: [[{raw}]]"))

    if not citations and not malformed:
        report.errors.append(CitationIssue("missing", "The answer contains no citations."))

    for cit in citations:
        if known_ids is not None and cit.chunk_id not in known_ids:
            report.errors.append(CitationIssue(
                "unknown_source", "This chunk does not exist in the index.", cit.chunk_id))
            continue

        chunk = by_id.get(cit.chunk_id)
        if chunk is None:
            report.errors.append(CitationIssue(
                "not_retrieved", "Cited chunk was not among the retrieved passages.", cit.chunk_id))
            continue

        if len(cit.quote.split()) < MIN_QUOTE_WORDS:
            report.errors.append(CitationIssue(
                "quote_too_short", f'Quote "{cit.quote}" is under {MIN_QUOTE_WORDS} words.', cit.chunk_id))
        elif normalize(cit.quote) not in normalize(chunk.text):
            report.errors.append(CitationIssue(
                "quote_not_found", f'Quote "{cit.quote}" does not appear in the chunk.', cit.chunk_id))

    report.warnings.extend(_stale_source_warnings(citations, by_id))
    return report


STOPWORDS = {"the", "and", "for", "from", "with", "that", "this", "are", "was",
             "its", "your", "you", "not", "any", "all", "has", "have", "will"}
OVERLAP_THRESHOLD = 0.6


def _key_words(text: str) -> set[str]:
    """Content words of a text: numbers, plus words of 3+ letters that aren't stopwords."""
    words = re.findall(r"[a-z0-9]+", normalize(text))
    return {w for w in words if w.isdigit() or (len(w) >= 3 and w not in STOPWORDS)}


def _stale_source_warnings(citations: list[Citation], by_id: dict) -> list[CitationIssue]:
    """Warn when a quote is from an older source and a NEWER retrieved source
    from a different document talks about the same thing but wasn't cited.

    "Same thing" = most of the quote's key words also appear in the newer chunk.
    Only a warning: the older document can still be right (e.g. a purchase
    made before the newer policy took effect).
    """
    cited_sources = {by_id[c.chunk_id].source for c in citations if c.chunk_id in by_id}
    warnings = []
    for cit in citations:
        chunk = by_id.get(cit.chunk_id)
        quote_words = _key_words(cit.quote)
        if chunk is None or not quote_words:
            continue
        for other in by_id.values():
            if other.source in cited_sources or other.doc_date <= chunk.doc_date:
                continue
            overlap = len(quote_words & _key_words(other.text)) / len(quote_words)
            if overlap >= OVERLAP_THRESHOLD:
                warnings.append(CitationIssue(
                    "possibly_stale",
                    f"Cited {chunk.source} ({chunk.doc_date}), but newer {other.chunk_id} "
                    f"({other.doc_date}) covers the same topic and wasn't cited.",
                    cit.chunk_id,
                ))
    return warnings
