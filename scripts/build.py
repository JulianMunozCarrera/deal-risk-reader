"""Turn the PDFs into everything the app needs. Saves to data/out.

    python scripts/build.py            free: reads the text on this computer
    python scripts/build.py --azure    risk pages go through Document Intelligence,
                                       then embeddings, AI Search and the AI scorecard

Results from Azure are saved, so running it again does not pay again.
"""

import argparse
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
    """The whole report as text. With Azure, the risk pages are read by Document Intelligence."""
    path = DATA / "reports" / report["file"]
    if not path.exists():
        raise SystemExit(f"Missing {path.name}. Run python3 scripts/get_reports.py first.")
    pages = {p["page"]: p for p in read_local(path, 1, 10_000)}
    if azure:
        first, last = report["risk_pages"]
        print(f"  Document Intelligence: {last - first + 1} pages (the free tier has 500 a month)")
        for page in read_with_azure(path, first, last, settings, DATA / "pages" / str(report["year"])):
            # It does not mark bold text, so the risk names still come from the local reader
            names = [b["lead"] for b in pages[page["page"]]["blocks"] if b["kind"] == "text" and b["lead"]]
            for block in page["blocks"]:
                if block["kind"] == "text":
                    block["lead"] = next((n for n in names if block["text"].startswith(n)), "")
            pages[page["page"]] = page
    return {
        "company": report["company"],
        "year": report["year"],
        "reader": "azure" if azure else "local",
        "pages": [pages[n] for n in sorted(pages)],
    }


def ai_layer(old, new, rows, settings, client):
    """Scorecard and better or worse. One short call for each risk."""
    usage = model.Usage()
    for year, found in ((old["year"], old["risks"]), (new["year"], new["risks"])):
        for risk in found:
            risk["score"] = risks.score_risk(risk, client, settings, usage)
            print(f"  {year} {risk['name']}: {(risk['score'] or {}).get('seriousness', 'quote failed')}")
    for row in rows:
        if row["label"] == "changed":
            before = next(
                r
                for r in old["risks"]
                if r["page"] == row["old_page"] and r["name"] == (row["old_name"] or row["name"])
            )
            after = next(r for r in new["risks"] if r["page"] == row["new_page"] and r["name"] == row["name"])
            row["judgement"] = risks.judge_change(before, after, client, settings, usage)
    return usage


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
        text = read(report, settings, azure)
        store.save(f"report_{report['year']}.json", text)
        found = risks.list_risks(text, report["risks_start"], report["risks_end"])
        chunks += chunk_report(text)
        years.append({"company": report["company"], "year": report["year"], "risks": found})
        print(f"  {len(text['pages'])} pages, {len(found)} named risks")
    old, new = sorted(years, key=lambda y: y["year"])[-2:]
    rows = risks.compare(old["risks"], new["risks"])
    store.save("chunks.json", chunks)

    if azure:
        client = openai_client(settings)
        usage = model.Usage()
        vectors = model.embed(client, settings, [f"{c['section']}\n{c['text']}" for c in chunks], usage)
        np.save(store.OUT / "vectors.npy", np.array(vectors, dtype=np.float32))
        index.make_index(settings, len(vectors[0]))
        index.upload(settings, chunks, vectors)
        more = ai_layer(old, new, rows, settings, client)
        usage.tokens_in, usage.tokens_out = more.tokens_in, more.tokens_out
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
