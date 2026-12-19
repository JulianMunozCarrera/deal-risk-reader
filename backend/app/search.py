"""Finds the best pieces for a question. Three kinds of search:

  keyword  finds the same words. Good for names and exact terms.
  vector   finds the same meaning, even with other words. Needs embeddings.
  hybrid   runs both and mixes the two ranked lists.

There are two engines with the same behaviour. Azure AI Search is the real one.
LocalSearch does the same job in memory, for tests and for running without keys.
"""

import math
import re
from collections import Counter, defaultdict

import numpy as np

KINDS = ("keyword", "vector", "hybrid")
COMMON = set(
    "a an and are as at be by do does did for from has have how in is it its of on or our s that the their "
    "there this to was were what when which who why will with about company".split()
)


def words(text):
    """Lower case words, without very common ones. Plurals lose their s."""
    found = re.findall(r"[a-z0-9]+", text.lower())
    return [
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in found
        if w not in COMMON
    ]


def mix(ranked_lists, k=60):
    """Reciprocal rank fusion. A piece gets 1 / (k + place) points from each list.

    It only looks at places, not scores, because keyword and vector scores
    are on different scales and can not be added. Azure does the same.
    """
    points = defaultdict(float)
    for ranked in ranked_lists:
        for place, item in enumerate(ranked, start=1):
            points[item] += 1 / (k + place)
    return sorted(points, key=lambda item: (-points[item], item))


class LocalSearch:
    def __init__(self, chunks, vectors=None):
        self.chunks = chunks
        self.counts = [Counter(words(f"{c['section']} {c['text']}")) for c in chunks]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / max(1, len(self.lengths))
        self.seen_in = Counter(word for count in self.counts for word in count)
        self.vectors = None
        if vectors is not None and len(vectors):
            table = np.asarray(vectors, dtype=np.float32)
            self.vectors = table / np.linalg.norm(table, axis=1, keepdims=True)

    @property
    def kinds(self):
        return KINDS if self.vectors is not None else ("keyword",)

    def _keyword(self, question, allowed, k1=1.2, b=0.75):
        """BM25. Rare words count more. Long pieces do not win just by being long."""
        scores = {}
        for i in allowed:
            total = 0.0
            for word in set(words(question)):
                times = self.counts[i][word]
                if not times:
                    continue
                n = self.seen_in[word]
                rare = math.log(1 + (len(self.chunks) - n + 0.5) / (n + 0.5))
                size = k1 * (1 - b + b * self.lengths[i] / self.average)
                total += rare * times * (k1 + 1) / (times + size)
            if total:
                scores[i] = total
        return sorted(scores, key=lambda i: (-scores[i], i))

    def _vector(self, vector, allowed):
        vector = np.asarray(vector, dtype=np.float32)
        close = self.vectors @ (vector / np.linalg.norm(vector))
        return sorted(allowed, key=lambda i: (-float(close[i]), i))

    def search(self, question, kind="hybrid", top=5, year=None, vector=None):
        allowed = [i for i, c in enumerate(self.chunks) if year is None or c["year"] == year]
        if kind == "keyword":
            order = self._keyword(question, allowed)
        elif self.vectors is None or vector is None:
            raise ValueError(f"{kind} search needs embeddings")
        elif kind == "vector":
            order = self._vector(vector, allowed)
        else:
            order = mix([self._keyword(question, allowed)[:50], self._vector(vector, allowed)[:50]])
        return [self.chunks[i] for i in order[:top]]


class AzureSearch:
    kinds = KINDS

    def __init__(self, settings, client=None):
        if client is None:
            from azure.core.credentials import AzureKeyCredential
            from azure.search.documents import SearchClient

            client = SearchClient(
                settings.search_endpoint, settings.search_index, AzureKeyCredential(settings.search_key)
            )
        self.client = client

    def search(self, question, kind="hybrid", top=5, year=None, vector=None):
        from azure.search.documents.models import VectorizedQuery

        if kind not in KINDS:
            raise ValueError(f"unknown kind of search: {kind}")
        queries = None
        if kind != "keyword":
            if vector is None:
                raise ValueError(f"{kind} search needs embeddings")
            queries = [VectorizedQuery(vector=list(vector), k_nearest_neighbors=50, fields="vector")]
        found = self.client.search(
            search_text=None if kind == "vector" else question,
            vector_queries=queries,
            filter=None if year is None else f"year eq {int(year)}",
            select=["id", "company", "year", "page", "section", "text"],
            top=top,
        )
        return [{k: row[k] for k in ("id", "company", "year", "page", "section", "text")} for row in found]
