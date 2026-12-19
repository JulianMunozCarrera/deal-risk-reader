"""The special part: the list of risks, and what changed since last year.

There are two layers.

Layer 1 needs no AI. The report already names its risks in bold. We match the names
between two years, then compare the text sentence by sentence. This is exact. It can
say WHAT changed, with both pages, but not what it means.

Layer 2 asks the model what it means: what type of risk, how serious, better or worse.
Its quotes go through the same checker as the answers do.
"""

import difflib
import math
import re
from collections import Counter
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field
from scipy.optimize import linear_sum_assignment

from . import model
from .answer import plain, quote_is_real
from .search import words

SAME_RISK = 0.45  # below this, two texts are about different risks
SAME_SENTENCE = 0.82  # above this, a sentence was reworded, not replaced


# Layer 1: no AI


def list_risks(report, start, end):
    """Every named risk between two headings, in the order the company printed them."""
    risks, open_risk, inside, done = [], None, False, False
    for page in report["pages"]:
        for block in page["blocks"]:
            done = done or (inside and block["kind"] == "heading" and plain(block["text"]) == plain(end))
            if done:
                break
            if block["kind"] == "heading" and plain(block["text"]) == plain(start):
                inside = True
                continue
            if block["kind"] == "heading":
                # A section title closes the risk above it. Without this, the
                # introduction of the next section sticks to the wrong risk.
                open_risk = None
            if not inside or block["kind"] == "heading":
                continue
            name, text = block.get("lead", ""), block["text"]
            if name:
                text = text[len(name) :].strip() if text.startswith(name) else text
                open_risk = {"name": name, "page": page["page"], "parts": []}
                risks.append(open_risk)
            if open_risk and text:
                open_risk["parts"].append({"page": page["page"], "text": text})
    if not inside:
        raise ValueError(f"Could not find the heading: {start}")
    return risks


def sentences(risk):
    """The sentences of one risk, each with the page it starts on."""
    found = []
    for text, starts in _join_pages(risk["parts"]):
        at = 0
        for sentence in re.split(r"(?<=[.!?;:])\s+(?=[A-Z(\u201c\"])", text):
            at = text.index(sentence, at)
            page = [page for start, page in starts if start <= at][-1]
            if len(sentence.split()) >= 4:
                found.append({"page": page, "text": sentence.strip()})
            at += len(sentence)
    return found


def _join_pages(parts):
    """A paragraph that runs onto the next page comes back as two parts. Join them.

    Gives back (text, [(where in the text a page starts, page number), ...]).
    """
    joined = []
    for part in parts:
        if joined:
            text, starts = joined[-1]
            if part["page"] > starts[-1][1] and not re.search(r"[.!?:]$", text):
                starts.append((len(text) + 1, part["page"]))
                joined[-1] = (f"{text} {part['text']}", starts)
                continue
        joined.append((part["text"], [(0, part["page"])]))
    return joined


def _closeness(a, b):
    """How much two texts share, from 0 to 1. Cosine of word counts."""
    one, two = Counter(words(a)), Counter(words(b))
    shared = sum(one[w] * two[w] for w in one)
    size = math.sqrt(sum(v * v for v in one.values()) * sum(v * v for v in two.values()))
    return shared / size if size else 0.0


def match_risks(old, new):
    """Pair up last year's risks with this year's. Same name first, then similar text."""
    pairs, left_old, left_new = [], list(old), list(new)
    for risk in new:
        twin = next((o for o in left_old if plain(o["name"]) == plain(risk["name"])), None)
        if twin:
            pairs.append((twin, risk))
            left_old.remove(twin)
            left_new.remove(risk)
    if left_old and left_new:
        # Try every pairing at once and keep the best set, so one risk is never used twice
        table = np.array([[_closeness(_all_text(o), _all_text(n)) for n in left_new] for o in left_old])
        rows, cols = linear_sum_assignment(-table)
        good = [(left_old[r], left_new[c]) for r, c in zip(rows, cols) if table[r, c] >= SAME_RISK]
        pairs += good
        left_old = [o for o in left_old if all(o is not g[0] for g in good)]
        left_new = [n for n in left_new if all(n is not g[1] for g in good)]
    return pairs, left_old, left_new


def _all_text(risk):
    return " ".join([risk["name"], *(p["text"] for p in risk["parts"])])


def _no_years(text):
    """A report always moves its own dates forward. That is not a change in risk.

    Spaces are ignored too, because some PDFs store "As a" as "A s a".
    """
    return re.sub(r"\s", "", re.sub(r"\b(19|20)\d\d\b", "YEAR", plain(text)))


def changed_sentences(old, new):
    """Which sentences were added, removed or reworded."""
    before, after = sentences(old), sentences(new)
    keys_before, keys_after = [_no_years(s["text"]) for s in before], [_no_years(s["text"]) for s in after]
    count_before, count_after = Counter(keys_before), Counter(keys_after)
    removed = [s for s, k in zip(before, keys_before) if not count_after[k]]
    added = [s for s, k in zip(after, keys_after) if not count_before[k]]

    scores = sorted(
        (
            (difflib.SequenceMatcher(None, plain(o["text"]), plain(n["text"]), autojunk=False).ratio(), i, j)
            for i, o in enumerate(removed)
            for j, n in enumerate(added)
        ),
        reverse=True,
    )
    used_old, used_new, reworded = set(), set(), []
    for score, i, j in scores:
        if score < SAME_SENTENCE:
            break
        if i not in used_old and j not in used_new:
            used_old.add(i)
            used_new.add(j)
            reworded.append({"old": removed[i], "new": added[j]})
    total = sum(len(s["text"].split()) for s in before + after) or 1
    added = [s for j, s in enumerate(added) if j not in used_new]
    removed = [s for i, s in enumerate(removed) if i not in used_old]
    moved = sum(len(s["text"].split()) for s in added + removed)
    return {"added": added, "removed": removed, "reworded": reworded, "new_text_percent": 100 * moved / total}


def compare(old_risks, new_risks):
    """One row for each risk, with a page from each year.

    new, gone   only in one of the two reports
    changed     whole sentences were added or removed
    reworded    the same sentences with small edits
    same        not one word is different, apart from dates
    """
    pairs, gone, new = match_risks(old_risks, new_risks)
    rows = []
    for old, now in pairs:
        change = changed_sentences(old, now)
        label = "changed" if change["added"] or change["removed"] else "same"
        if label == "same" and change["reworded"]:
            label = "reworded"
        rows.append({"label": label, **_row(old, now), **change})
    rows += [{"label": "new", **_row(None, n), **_nothing(added=sentences(n))} for n in new]
    rows += [{"label": "gone", **_row(o, None), **_nothing(removed=sentences(o))} for o in gone]
    order = {"new": 0, "gone": 1, "changed": 2, "reworded": 3, "same": 4}
    return sorted(rows, key=lambda r: (order[r["label"]], -r["new_text_percent"], r["name"]))


def _row(old, new):
    return {
        "name": (new or old)["name"],
        "old_name": old["name"] if old and new and plain(old["name"]) != plain(new["name"]) else None,
        "old_page": old and old["page"],
        "new_page": new and new["page"],
    }


def _nothing(added=(), removed=()):
    return {"added": list(added), "removed": list(removed), "reworded": [], "new_text_percent": 100.0}


# Layer 2: the model


class Score(BaseModel):
    type: Literal["market", "legal", "climate", "cyber", "debt", "operations"]
    seriousness: int = Field(ge=1, le=5)
    reason: str
    quote: str


class Change(BaseModel):
    direction: Literal["worse", "better", "unclear"]
    summary: str
    old_quote: str
    new_quote: str


SCORE_RULES = """You read one risk from a company's annual report and fill in a scorecard.
- type: the closest one from the list.
- seriousness: 1 is a minor annoyance, 3 could hurt a year's results, 5 could threaten the company.
  Judge only from the text. Do not use anything you already know about the company.
- reason: one plain sentence that says why you picked that number.
- quote: 6 to 30 words copied exactly from the text, that support the reason."""

CHANGE_RULES = """You compare how a company describes the same risk in two annual reports.
- direction: worse, better or unclear. Pick unclear if the change is only about wording.
- summary: one plain sentence that says what is different.
- old_quote and new_quote: 6 to 30 words copied exactly from each year's text that show the change."""


def _on_one_page(quote, parts):
    """The page a quote is on, or None."""
    return next((p["page"] for p in parts if quote_is_real(quote, p["text"])), None)


def score_risk(risk, client, settings, usage):
    """Type, seriousness and reason for one risk. None if the quote is not real."""
    text = "\n\n".join(p["text"] for p in risk["parts"])
    reply = model.ask(client, settings, SCORE_RULES, {"name": risk["name"], "text": text}, Score, usage)
    page = _on_one_page(reply.quote, risk["parts"])
    if page is None:
        return None
    return {**reply.model_dump(), "quote_page": page}


def judge_change(old, new, client, settings, usage):
    """Better or worse, in one sentence. None if either quote is not real."""
    data = {
        "name": new["name"],
        "text": {
            "last_year": "\n\n".join(p["text"] for p in old["parts"]),
            "this_year": "\n\n".join(p["text"] for p in new["parts"]),
        },
    }
    reply = model.ask(client, settings, CHANGE_RULES, data, Change, usage)
    pages = _on_one_page(reply.old_quote, old["parts"]), _on_one_page(reply.new_quote, new["parts"])
    if None in pages:
        return None
    return {**reply.model_dump(), "old_quote_page": pages[0], "new_quote_page": pages[1]}
