"""Scores the system on questions whose answers a person looked up. See eval/README.md.

python eval/run_eval.py            ask every question with every kind of search
python eval/run_eval.py --grade    after filling in the "right" column
"""

import argparse
import csv
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import model, store  # noqa: E402
from app.answer import answer  # noqa: E402
from app.config import Settings, openai_client  # noqa: E402

QUESTIONS = ROOT / "eval" / "questions.jsonl"
RUNS, RESULTS = ROOT / "eval" / "runs", ROOT / "eval" / "results"
SHEET = RUNS / "to_grade.csv"


def load_questions(path=QUESTIONS):
    if not path.exists():
        raise SystemExit("There is no eval/questions.jsonl yet. Read eval/README.md to make one.")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for row in rows:
        if bool(row["answer"]) != bool(row["pages"]):
            raise SystemExit(f"Question {row['id']}: give both an answer and pages, or neither")
    return rows


def ask_all(questions, kinds, search, client, settings, top=5):
    rows = []
    for kind in kinds:
        for q in questions:
            usage, began = model.Usage(), time.perf_counter()
            vector = model.embed(client, settings, [q["question"]], usage)[0] if kind != "keyword" else None
            chunks = search.search(q["question"], kind, top, q["year"], vector)
            row = {
                "id": q["id"],
                "kind": kind,
                "question": q["question"],
                "expected": q["answer"] or "NOT IN THE REPORT",
                "right_page_found": int(any(c["page"] in q["pages"] for c in chunks)) if q["pages"] else "",
                "found": "", "said": "", "cited_right_page": "", "seconds": "", "dollars": "", "right": "",
            }  # fmt: skip
            if client:
                result = answer(q["question"], chunks, client, settings, usage)
                cited = {c["page"] for claim in result["claims"] for c in claim["citations"]}
                row |= {
                    "found": int(result["found"]),
                    "said": " ".join(c["text"] for c in result["claims"]) or result["message"],
                    "cited_right_page": int(bool(cited & set(q["pages"]))) if q["pages"] and cited else "",
                    "seconds": round(time.perf_counter() - began, 2),
                    "dollars": usage.dollars(settings),
                }
                if not q["pages"]:
                    row["right"] = "n" if result["found"] else "y"  # this one needs no person
            rows.append(row)
    return rows


def percent(values):
    """Percent of yes answers, or a dash when there is nothing to count."""
    values = [v for v in values if v not in ("", None)]
    return f"{100 * sum(int(v) for v in values) / len(values):.0f}% ({len(values)})" if values else "-"


def average(values, shape):
    values = [float(v) for v in values if v not in ("", None, "None")]
    return shape.format(sum(values) / len(values)) if values else "-"


def table(rows):
    """One column for each kind of search. The number in brackets is how many were counted."""
    kinds = list(dict.fromkeys(r["kind"] for r in rows))
    groups = {k: [r for r in rows if r["kind"] == k] for k in kinds}

    def real(k):
        return [r for r in groups[k] if r["expected"] != "NOT IN THE REPORT"]

    def absent(k):
        return [r for r in groups[k] if r["expected"] == "NOT IN THE REPORT"]

    grade = {"y": 1, "n": 0}
    lines = {
        "Right page in the top 5": lambda k: percent(r["right_page_found"] for r in real(k)),
        "Answer is right (graded by hand)": lambda k: percent(
            grade.get(r["right"].strip().lower(), "") for r in real(k)
        ),
        "Citation is on the right page": lambda k: percent(r["cited_right_page"] for r in real(k)),
        'Said "not found" when it should': lambda k: percent(
            grade.get(r["right"].strip().lower(), "") for r in absent(k)
        ),
        "Seconds for each question": lambda k: average((r["seconds"] for r in groups[k]), "{:.1f}"),
        "Dollars for each question": lambda k: average((r["dollars"] for r in groups[k]), "{:.4f}"),
    }
    out = [f"| | {' | '.join(kinds)} |", "|---" * (len(kinds) + 1) + "|"]
    out += [f"| {name} | {' | '.join(str(line(k)) for k in kinds)} |" for name, line in lines.items()]
    return "\n".join(out)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--grade", action="store_true")
    if options.parse_args().grade:
        with SHEET.open(newline="") as file:
            rows = list(csv.DictReader(file))
        left = sum(1 for r in rows if r["said"] and r["right"].strip().lower() not in ("y", "n"))
        if left:
            raise SystemExit(f"{left} answers still need y or n in the 'right' column of {SHEET}")
    else:
        settings = Settings()
        client = openai_client(settings) if settings.has_openai else None
        search = store.searcher(settings)
        if search is None:
            raise SystemExit("Run python scripts/build.py first.")
        rows = ask_all(load_questions(), search.kinds, search, client, settings)
        RUNS.mkdir(exist_ok=True)
        with SHEET.open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        print(f"Saved {SHEET}. Fill in the 'right' column, then run this again with --grade.\n")
    RESULTS.mkdir(exist_ok=True)
    result = table(rows)
    (RESULTS / "results.md").write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    main()
