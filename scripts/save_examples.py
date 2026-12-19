"""Answer a few questions once and save the answers. The site then shows them for free,
even when the daily limit is used up.

    python scripts/save_examples.py        (calls Azure, costs a little)
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app import model, store  # noqa: E402
from app.answer import answer  # noqa: E402
from app.config import Settings, openai_client  # noqa: E402

QUESTIONS = [
    (2025, "How could a cyber attack hurt the company?"),
    (2025, "What are the risks of sourcing generic drugs another way?"),
    (2025, "What could happen if workers go on strike?"),
    (2024, "What does the company say about climate change?"),
]


def main():
    settings = Settings()
    if not settings.has_openai:
        raise SystemExit("Fill in .env first.")
    client, search, saved = openai_client(settings), store.searcher(settings), []
    for year, question in QUESTIONS:
        usage = model.Usage()
        vector = model.embed(client, settings, [question], usage)[0]
        result = answer(question, search.search(question, "hybrid", 5, year, vector), client, settings, usage)
        print(f"{'saved  ' if result['found'] else 'skipped'} {year} {question}")
        if result["found"]:
            saved.append({"question": question, "year": year, "result": {**result, "mode": "answer"}})
    store.save("examples.json", saved)


if __name__ == "__main__":
    main()
