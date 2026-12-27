# Split a report into pieces for search

import re

SIZE = 1200  # characters, about 200 words
OVERLAP = 300  # max length to repeat


# Split one page into pieces
def chunk_page(blocks, size=SIZE, overlap=OVERLAP):
    pieces, current, repeated = [], [], False

    def close():
        nonlocal current, repeated
        # Skip if only the repeated text is left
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


# Split a long paragraph by sentence
def _fit(text, size):
    if len(text) <= size:
        return [text]
    parts = [""]
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if parts[-1] and len(parts[-1]) + len(sentence) + 1 > size:
            parts.append("")
        parts[-1] = f"{parts[-1]} {sentence}".strip()
    return parts


# Split a full report, with page numbers
def chunk_report(report, size=SIZE, overlap=OVERLAP):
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


# Current section name
def _section_at(blocks, text, before):
    found = before
    for block in blocks:
        name = block["text"] if block["kind"] == "heading" else block.get("lead", "")
        if 3 < len(name) < 120 and name in text:
            found = name
    return found
