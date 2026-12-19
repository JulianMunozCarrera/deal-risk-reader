"""Loads what scripts/build.py made: report text, pieces, embeddings, risks and comparison."""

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


def searcher(settings):
    """Azure AI Search when it is set up. If not, the same thing in memory."""
    if settings.has_search and settings.has_openai:
        return AzureSearch(settings)
    chunks = load("chunks.json")
    if chunks is None:
        return None
    vectors = OUT / "vectors.npy"
    usable = settings.has_openai and vectors.exists()
    return LocalSearch(chunks, np.load(vectors) if usable else None)
