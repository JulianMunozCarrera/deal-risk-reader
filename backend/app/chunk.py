"""Cuts a report into small pieces that can be searched.

Why cut at all? A whole report is too long to search well or to send to a model.
Why not tiny? One sentence on its own loses its meaning.

Rules:
  1. A piece never crosses a page. So its page number is always right.
  2. A piece is a few whole paragraphs. Paragraphs are never cut in half,
     unless one is longer than a whole piece.
  3. The last short paragraph is repeated at the start of the next piece, so an
     idea that sits on the border is found from both sides.
  4. A table is kept whole, as its own piece.
"""

import re

SIZE = 1200  # characters, about 200 words
OVERLAP = 300  # a paragraph longer than this is not repeated


def chunk_page(blocks, size=SIZE, overlap=OVERLAP):
    """Blocks of one page to a list of texts."""
    pieces, current, repeated = [], [], False

    def close():
        nonlocal current, repeated
        # Do not save a piece that only holds the repeated paragraph
        if current and not (repeated and len(current) == 1):
            pieces.append("\n\n".join(current))
        last = current[-1] if current else ""
        current = [last] if last and len(last) <= overlap else []
        repeated = bool(current)

    for block in blocks:
        if block["kind"] == "table":
            close()
            current, repeated = [], False
            pieces.append(block["text"])
            continue
        for part in _fit(block["text"], size):
            if current and len("\n\n".join([*current, part])) > size:
                close()
                if current and len("\n\n".join([*current, part])) > size:
                    current, repeated = [], False
            current.append(part)
            if len(current) > 1:
                repeated = False
    if current and not (repeated and len(current) == 1):
        pieces.append("\n\n".join(current))
    return pieces


def _fit(text, size):
    """Cut a very long paragraph at the ends of sentences."""
    if len(text) <= size:
        return [text]
    parts = [""]
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if parts[-1] and len(parts[-1]) + len(sentence) + 1 > size:
            parts.append("")
        parts[-1] = f"{parts[-1]} {sentence}".strip()
    return parts


def chunk_report(report, size=SIZE, overlap=OVERLAP):
    """A whole report to pieces that know where they came from."""
    chunks, section = [], ""
    for page in report["pages"]:
        for number, text in enumerate(chunk_page(page["blocks"], size, overlap), start=1):
            section = _section_at(page["blocks"], text, section)
            chunks.append(
                {
                    "id": f"{report['company']}-{report['year']}-p{page['page']}-{number}".lower(),
                    "company": report["company"],
                    "year": report["year"],
                    "page": page["page"],
                    "section": section,
                    "text": text,
                }
            )
    return chunks


def _section_at(blocks, text, before):
    """The last heading or bold name inside this piece, or the one that was already open."""
    found = before
    for block in blocks:
        name = block["text"] if block["kind"] == "heading" else block.get("lead", "")
        if 3 < len(name) < 120 and name in text:
            found = name
    return found
