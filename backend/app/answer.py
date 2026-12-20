"""Writes an answer from the best pieces, then checks every quote in code.

The model is never trusted on its own. It must give a page and an exact quote for
every claim. If the quote is not really on that page, the claim is thrown away.
"""

import re
import unicodedata

from pydantic import BaseModel

from . import model

NOT_FOUND = "I could not find that in this report."

# One skipped word is enough for the checker to refuse a quote, so the model is told exactly how to copy.
QUOTE_RULE = """- A quote is one unbroken piece of the text, copied word for word, 6 to 30 words long.
  It may start or stop in the middle of a sentence. Never skip words, join two pieces,
  change a word or write "...". A short quote is better than a long one."""

RULES = f"""You answer questions about one company's annual report.
- Use only the passages you are given. Do not use anything you already know.
- Split the answer into short claims. Each claim is one plain sentence.
- Every claim needs at least one citation: the page number of the passage, and a quote.
{QUOTE_RULE}
- If the passages do not answer the question, set found to false and give no claims.
- Never guess. Saying that it is not there is a good answer."""


class Citation(BaseModel):
    page: int
    quote: str


class Claim(BaseModel):
    text: str
    citations: list[Citation]


class Answer(BaseModel):
    found: bool
    claims: list[Claim]


def plain(text):
    """Make two texts easy to compare: same quotes, same dashes, same spaces, lower case."""
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    text = re.sub(r"[\u2018\u2019\u201a\u201b`\u00b4]", "'", text)
    text = re.sub(r"[\u201c\u201d\u201e\u00ab\u00bb]", '"', text)
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    text = re.sub(r"\s*-\s*", "-", text)
    return re.sub(r"\s+", " ", text).strip().strip("\"'. ").lower()


def quote_is_real(quote, page_text, shortest=4):
    """True only if the whole quote is on the page, word for word.

    >>> quote_is_real("demand may fall if prices rise", "We think demand may fall if prices rise.")
    True
    >>> quote_is_real("demand will fall if prices rise", "We think demand may fall if prices rise.")
    False

    Quotes under 4 words are refused. "the Company" is on every page and proves nothing.
    """
    wanted, page = plain(quote), plain(page_text)
    if len(re.findall(r"\w+", quote)) < shortest:
        return False
    # The spaces stop "art of the deal" from matching inside "part of the dealer"
    return re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", page) is not None


def keep_proven(claims, pages):
    """Drop every citation that fails, then every claim with no citation left.

    claims: what the model said. pages: {page number: text of that page}.
    Gives back (kept claims, how many claims were dropped).
    """
    kept = []
    for claim in claims:
        good = [c for c in claim.citations if quote_is_real(c.quote, pages.get(c.page, ""))]
        if good:
            kept.append(Claim(text=claim.text, citations=good))
    return kept, len(claims) - len(kept)


def answer(question, chunks, client, settings, usage):
    """Ask the model, check the proof, and only then give an answer."""
    if not chunks:
        return {"found": False, "claims": [], "dropped": 0, "message": NOT_FOUND}
    data = {
        "question": question,
        "passages": [{"page": c["page"], "section": c["section"], "text": c["text"]} for c in chunks],
    }
    reply = model.ask(client, settings, RULES, data, Answer, usage)
    # Only pages the model was shown count. A true quote from a page it never saw is luck.
    pages = {}
    for chunk in chunks:
        pages[chunk["page"]] = pages.get(chunk["page"], "") + "\n" + chunk["text"]
    kept, dropped = keep_proven(reply.claims if reply.found else [], pages)
    return {
        "found": bool(kept),
        "claims": [claim.model_dump() for claim in kept],
        "dropped": dropped,
        "message": "" if kept else NOT_FOUND,
    }
