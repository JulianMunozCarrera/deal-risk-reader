"""PDF to text that remembers its page numbers.

Two readers, same output:
  azure  Document Intelligence. Best with tables.
  local  pdfplumber, on this computer. Free, and needs no key.

Output: {"company", "year", "reader", "pages": [{"page": 40, "blocks": [...]}]}
A block is {"kind": "text" | "heading" | "table", "text": "...", "lead": "..."}.
"lead" is the bold name at the start of a paragraph, when there is one.

Page numbers are PDF page numbers, counted from 1. That is what the PDF viewer needs.
They are usually not the numbers printed at the bottom of the page.
"""

import io
import json
import re
import time

PAGES_PER_SPLIT = 2  # the free tier of Document Intelligence reads 2 pages at a time
MAX_SPLIT_BYTES = 4 * 1024 * 1024
SECONDS_BETWEEN_CALLS = 1.2  # the free tier allows 1 call per second


def real_page(split_number, page_in_split, first_page=1):
    """Turn "page 1 of split file 14" back into the page of the real PDF.

    Split files and pages are both counted from 1. Split 1 starts at first_page.

    >>> real_page(1, 1)
    1
    >>> real_page(14, 1)
    27
    >>> real_page(2, 2, first_page=40)
    43
    """
    if split_number < 1 or not 1 <= page_in_split <= PAGES_PER_SPLIT:
        raise ValueError(f"no such page: split {split_number}, page {page_in_split}")
    return first_page + (split_number - 1) * PAGES_PER_SPLIT + (page_in_split - 1)


def split_pdf(path, first, last):
    """Cut pages first..last into small PDFs. Gives back (split_number, bytes)."""
    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(path)
    last = min(last, len(reader.pages))
    for number, start in enumerate(range(first, last + 1, PAGES_PER_SPLIT), start=1):
        writer = PdfWriter()
        for page in range(start, min(start + PAGES_PER_SPLIT, last + 1)):
            writer.add_page(reader.pages[page - 1])
        writer.compress_identical_objects()
        out = io.BytesIO()
        writer.write(out)
        yield number, out.getvalue()


def read_with_azure(path, first, last, settings, cache, client=None, wait=SECONDS_BETWEEN_CALLS):
    """Send the PDF two pages at a time. Every answer is saved, so no page is paid for twice."""
    if client is None:
        from azure.ai.documentintelligence import DocumentIntelligenceClient
        from azure.core.credentials import AzureKeyCredential

        client = DocumentIntelligenceClient(
            settings.docintel_endpoint, AzureKeyCredential(settings.docintel_key)
        )
    cache.mkdir(parents=True, exist_ok=True)
    pages = {}
    for number, body in split_pdf(path, first, last):
        start = real_page(number, 1, first)
        saved = cache / f"page_{start:03}_{min(start + PAGES_PER_SPLIT - 1, last):03}.json"
        if saved.exists():
            result = json.loads(saved.read_text())
        else:
            if len(body) > MAX_SPLIT_BYTES:
                raise ValueError(f"Pages from {start} are over 4 MB, too big for the free tier")
            poller = client.begin_analyze_document("prebuilt-layout", io.BytesIO(body))
            result = poller.result().as_dict()
            saved.write_text(json.dumps(result))
            time.sleep(wait)
        for page_in_split, blocks in blocks_from_azure(result).items():
            pages[real_page(number, page_in_split, first)] = blocks
    return [{"page": p, "blocks": pages[p]} for p in sorted(pages)]


def blocks_from_azure(result):
    """Document Intelligence answer to our blocks, grouped by page inside the split file."""
    found, in_table = {}, []
    for table in result.get("tables", []):
        regions = table.get("boundingRegions") or [{"pageNumber": 1}]
        in_table += [(s["offset"], s["offset"] + s["length"]) for s in table.get("spans", [])]
        at = min((s["offset"] for s in table.get("spans", [])), default=0)
        block = {"kind": "table", "text": _table_text(table), "lead": ""}
        found.setdefault(regions[0]["pageNumber"], []).append((at, block))
    for part in result.get("paragraphs", []):
        if part.get("role") in ("pageHeader", "pageFooter", "pageNumber", "footnote"):
            continue
        at = part["spans"][0]["offset"] if part.get("spans") else 0
        if any(start <= at < end for start, end in in_table):
            continue
        kind = "heading" if part.get("role") in ("title", "sectionHeading") else "text"
        page = (part.get("boundingRegions") or [{"pageNumber": 1}])[0]["pageNumber"]
        text = tidy(part.get("content", ""))
        if text:
            found.setdefault(page, []).append((at, {"kind": kind, "text": text, "lead": ""}))
    return {page: [b for _, b in sorted(items, key=lambda i: i[0])] for page, items in found.items()}


def _table_text(table):
    rows = [["" for _ in range(table["columnCount"])] for _ in range(table["rowCount"])]
    for cell in table["cells"]:
        rows[cell["rowIndex"]][cell["columnIndex"]] = tidy(cell.get("content", ""))
    return "\n".join(" | ".join(row) for row in rows)


def read_local(path, first, last):
    """Read the text already stored in the PDF. Uses bold type to spot names and headings."""
    import pdfplumber

    pages = []
    with pdfplumber.open(path) as pdf:
        for number in range(first, min(last, len(pdf.pages)) + 1):
            page = pdf.pages[number - 1]
            pages.append({"page": number, "blocks": _local_blocks(_local_lines(page), page.height)})
            page.close()
    return pages


def _local_lines(page):
    """Lines of text, each with its position and the bold words it starts with."""
    words = page.extract_words(extra_attrs=["fontname", "size"], x_tolerance_ratio=0.17)
    lines = []
    for word in sorted(words, key=lambda w: (round(w["bottom"]), w["x0"])):
        if lines and abs(lines[-1]["bottom"] - word["bottom"]) <= 2.5:
            lines[-1]["words"].append(word)
        else:
            lines.append({"bottom": word["bottom"], "words": [word]})
    for line in lines:
        line["words"].sort(key=lambda w: w["x0"])
        bold = []
        for word in line["words"]:
            if not re.search(r"bold|black|semi|heavy|demi", word["fontname"], re.I):
                break
            bold.append(word["text"])
        line["bold"] = len(bold)
        line["text"] = " ".join(w["text"] for w in line["words"])
        line["bold_text"] = " ".join(bold)
        line["top"] = min(w["top"] for w in line["words"])
        line["size"] = max(w["size"] for w in line["words"])
        line["x0"], line["x1"] = line["words"][0]["x0"], line["words"][-1]["x1"]
    return lines


def _local_blocks(lines, height):
    """Join lines into paragraphs. A big gap or a new bold start begins a new one."""
    body = [line for line in lines if height * 0.055 < line["top"] and line["bottom"] < height * 0.945]
    blocks, last, full_bold = [], None, False
    for line in body:
        all_bold = line["bold"] == len(line["words"])
        gap = line["top"] - last["bottom"] if last else 99
        starts = (
            last is None
            or gap > 0.55 * line["size"]
            or (line["bold"] > 0 and not (full_bold and last["bold"] == len(last["words"])))
            or line["text"][:1] in "•▪●"
            or abs(line["size"] - last["size"]) > 1
        )
        if starts:
            blocks.append({"kind": "text", "text": line["text"], "lead": line["bold_text"]})
            full_bold = all_bold
        else:
            if full_bold and line["bold"]:
                blocks[-1]["lead"] += " " + line["bold_text"]
            full_bold = full_bold and all_bold
            blocks[-1]["text"] += "\n" + line["text"]
        last = line
    for block in blocks:
        block["text"], block["lead"] = tidy(block["text"]), tidy(block["lead"])
        if block["lead"] and block["lead"] == block["text"]:
            block["kind"] = "heading"
    return [b for b in blocks if b["text"]]


def tidy(text):
    """One space between words. Join words that were cut at the end of a line."""
    text = re.sub(r"\u00ad\s*", "", text)  # a soft hyphen only exists because of a line break
    text = re.sub(r"(\w-)\n(?=\w)", r"\1", text)  # a real hyphen stays
    text = re.sub(r"\bA s\b", "As", text)  # some PDFs store a gap inside this word
    return re.sub(r"\s+", " ", text).strip()
