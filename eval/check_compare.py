"""Checks the year over year comparison with a second PDF reader.

    python eval/check_compare.py

The comparison was made with pdfplumber. Here pypdf reads the same pages again. Then we
ask simple yes or no questions about every label and every sentence the app would show.
Spaces are ignored, because the two readers do not always put them in the same place.
"""

import json
import pathlib
import re
import sys

from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app import store  # noqa: E402
from app.answer import plain  # noqa: E402


def squash(text):
    return re.sub(r"\s", "", plain(text))


def main():
    found = store.load("compare.json")
    pages, section = {}, {}
    for report in store.reports():
        reader = PdfReader(ROOT / "data" / "reports" / report["file"])
        first, last = report["risk_pages"]
        texts = {n: squash(reader.pages[n - 1].extract_text()) for n in range(first, last + 1)}
        pages[report["year"]] = texts
        section[report["year"]] = "".join(texts.values())
    old, new = found["old"], found["new"]

    def starts_on(year, sentence):
        return squash(sentence["text"])[:40] in pages[year].get(sentence["page"], "")

    checks = {name: [] for name in ("name is on the page given", "sentence starts on the page given",
                                    "added sentence is not in the old report",
                                    "removed sentence is not in the new report")}  # fmt: skip
    for row in found["rows"]:
        for year, page in ((old, row["old_page"]), (new, row["new_page"])):
            if page:
                name = (row["old_name"] or row["name"]) if year == old else row["name"]
                checks["name is on the page given"].append(squash(name) in pages[year][page])
        for kind, year, other in (("added", new, old), ("removed", old, new)):
            for sentence in row[kind]:
                checks["sentence starts on the page given"].append(starts_on(year, sentence))
                checks[f"{kind} sentence is not in the {'old' if kind == 'added' else 'new'} report"].append(
                    squash(sentence["text"]) not in section[other]
                )
        for pair in row["reworded"]:
            checks["sentence starts on the page given"] += [
                starts_on(old, pair["old"]),
                starts_on(new, pair["new"]),
            ]

    result = {name: {"right": sum(answers), "out_of": len(answers)} for name, answers in checks.items()}
    result["labels"] = {}
    for row in found["rows"]:
        result["labels"][row["label"]] = result["labels"].get(row["label"], 0) + 1
    for name, value in result.items():
        print(f"{name}: {value}")
    path = ROOT / "eval" / "results" / "compare_check.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
