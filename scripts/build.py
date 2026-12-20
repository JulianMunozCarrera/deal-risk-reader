"""Turn the PDFs into everything the app needs. Saves to data/out.

    python scripts/build.py            free: reads the text on this computer
    python scripts/build.py --azure    risk pages go through Document Intelligence,
                                       then embeddings, AI Search and the AI scorecard

The pages and embeddings from Azure are saved, so running it again does not pay for them again.
The scorecard is asked again each time. That costs about one or two cents.
"""

import argparse
import hashlib
import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import index, model, risks, store  # noqa: E402
from app.chunk import chunk_report  # noqa: E402
from app.config import DATA, Settings, openai_client  # noqa: E402
from app.read_pdf import read_local, read_with_azure  # noqa: E402


def read(report, settings, azure):
    """Gives back two versions of the report.

    plain   always read on this computer. The risks and the comparison come from this one,
            because it can see bold names, and the result is the same with or without Azure.
    best    for search and answers. With Azure, Document Intelligence reads the risk pages.
    """
    path = DATA / "reports" / report["file"]
    if not path.exists():
        raise SystemExit(f"Missing {path.name}. Run python3 scripts/get_reports.py first.")
    plain = read_local(path, 1, 10_000)
    pages = {p["page"]: p for p in plain}
    if azure:
        first, last = report["risk_pages"]
        print(f"  Document Intelligence: {last - first + 1} pages (the free tier has 500 a month)")
        for page in read_with_azure(path, first, last, settings, DATA / "pages" / str(report["year"])):
            names = [b["lead"] for b in pages[page["page"]]["blocks"] if b["kind"] == "text" and b["lead"]]
            for block in page["blocks"]:
                if block["kind"] == "text":
                    block["lead"] = next((n for n in names if block["text"].startswith(n)), "")
            pages[page["page"]] = page
    about = {"company": report["company"], "year": report["year"]}
    return {**about, "pages": plain}, {**about, "pages": [pages[n] for n in sorted(pages)]}


def get_vectors(chunks, settings, client, usage):
    """One list of numbers for each piece. Paid for again only if the text or the model changed."""
    path = store.OUT / "vectors.npy"
    made_from = {"model": settings.embed, "texts": [f"{c['section']}\n{c['text']}" for c in chunks]}
    mark = hashlib.sha256(json.dumps(made_from).encode()).hexdigest()
    if path.exists() and store.load("vectors.json") == mark:
        return np.load(path).tolist()
    vectors = model.embed(client, settings, made_from["texts"], usage)
    np.save(path, np.array(vectors, dtype=np.float32))
    store.save("vectors.json", mark)
    return vectors


def ai_layer(old, new, rows, settings, client, usage):
    """Scorecard and better or worse. One short call for each risk, two if a quote was refused."""
    refused, total, first_try, proven = [], 0, 0, 0

    def count(result, before):
        nonlocal total, first_try, proven
        total += 1
        proven += result is not None
        first_try += len(refused) == before
        return result

    for year, found in ((old["year"], old["risks"]), (new["year"], new["risks"])):
        for risk in found:
            if year == new["year"]:
                twin = next((r for r in old["risks"] if r["name"] == risk["name"]), None)
                risk["score"] = risks.same_score(twin, risk) if twin else None
                if risk["score"]:
                    print(
                        f"  {year} {risk['name']}: {risk['score']['seriousness']} (same text as {old['year']})"
                    )
                    continue
            before = len(refused)
            risk["score"] = count(risks.score_risk(risk, client, settings, usage, refused), before)
            print(
                f"  {year} {risk['name']}: {(risk['score'] or {}).get('seriousness', 'quote refused twice')}"
            )
    for row in rows:
        if row["label"] == "changed":
            was = next(
                r
                for r in old["risks"]
                if r["page"] == row["old_page"] and r["name"] == (row["old_name"] or row["name"])
            )
            now = next(r for r in new["risks"] if r["page"] == row["new_page"] and r["name"] == row["name"])
            before = len(refused)
            row["judgement"] = count(risks.judge_change(was, now, client, settings, usage, refused), before)
            print(
                f"  Change in {row['name']}: {(row['judgement'] or {}).get('direction', 'quote refused twice')}"
            )
    store.save("refused.json", refused)
    print(f"  Quotes proven: {first_try} of {total} on the first try, {proven} of {total} in the end")


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--azure", action="store_true", help="use the Azure services (costs a little)")
    azure = options.parse_args().azure
    settings = Settings()
    if azure and not (settings.has_openai and settings.has_search and settings.has_docintel):
        raise SystemExit("Fill in .env first, then run python backend/check_setup.py")

    chunks, years = [], []
    for report in store.reports():
        print(f"{report['company']} {report['year']}")
        plain, best = read(report, settings, azure)
        found = risks.list_risks(plain, report["risks_start"], report["risks_end"])
        chunks += chunk_report(best)
        years.append({"company": report["company"], "year": report["year"], "risks": found})
        print(f"  {len(plain['pages'])} pages, {len(found)} named risks")
    old, new = sorted(years, key=lambda y: y["year"])[-2:]
    rows = risks.compare(old["risks"], new["risks"])
    store.save("chunks.json", chunks)

    if azure:
        client = openai_client(settings)
        usage = model.Usage()
        vectors = get_vectors(chunks, settings, client, usage)
        index.make_index(settings, len(vectors[0]))
        index.upload(settings, chunks, vectors)
        ai_layer(old, new, rows, settings, client, usage)
        print(f"  {usage}, dollars: {usage.dollars(settings)}")

    for year in (old, new):
        store.save(f"risks_{year['year']}.json", year)
    store.save(
        "compare.json", {"company": new["company"], "old": old["year"], "new": new["year"], "rows": rows}
    )
    labels = [row["label"] for row in rows]
    print(f"{len(chunks)} pieces of text")
    print(f"{old['year']} to {new['year']}:", {label: labels.count(label) for label in dict.fromkeys(labels)})


if __name__ == "__main__":
    main()
