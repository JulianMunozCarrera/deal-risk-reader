# Load the saved data

import json

import numpy as np

from .config import DATA, ROOT
from .search import AzureSearch, LocalSearch

OUT = DATA / "out"


def reports():
    return json.loads((ROOT / "backend" / "app" / "reports.json").read_text())


def load(name, default=None):
    path = OUT / name
    return json.loads(path.read_text()) if path.exists() else default


def save(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=1))


# Azure AI Search, or local search without keys
def searcher(settings):
    if settings.has_search and settings.has_openai:
        return AzureSearch(settings)
    chunks = load("chunks.json")
    if chunks is None:
        return None
    vectors = OUT / "vectors.npy"
    usable = settings.has_openai and vectors.exists()
    return LocalSearch(chunks, np.load(vectors) if usable else None)
