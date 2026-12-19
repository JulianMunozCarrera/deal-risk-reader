import types

import pytest

from app.search import AzureSearch, LocalSearch, mix, words

CHUNKS = [
    {
        "id": "a",
        "company": "T",
        "year": 2024,
        "page": 1,
        "section": "Cyber",
        "text": "Hackers could attack our systems.",
    },
    {
        "id": "b",
        "company": "T",
        "year": 2025,
        "page": 2,
        "section": "Climate",
        "text": "Floods and storms hurt stores.",
    },
    {
        "id": "c",
        "company": "T",
        "year": 2025,
        "page": 3,
        "section": "Cyber",
        "text": "A data breach could leak records.",
    },
]
VECTORS = [[1, 0, 0], [0, 1, 0], [0.9, 0.1, 0]]


def test_words_drop_common_ones_and_plurals():
    assert words("What are the main risks?") == ["main", "risk"]


def test_keyword_finds_the_same_word():
    assert LocalSearch(CHUNKS).search("storm", "keyword")[0]["id"] == "b"


def test_year_filter():
    found = LocalSearch(CHUNKS).search("cyber", "keyword", year=2025)
    assert [c["id"] for c in found] == ["c"]


def test_vector_finds_the_same_meaning():
    found = LocalSearch(CHUNKS, VECTORS).search("anything", "vector", vector=[1, 0, 0])
    assert [c["id"] for c in found] == ["a", "c", "b"]


def test_mix_rewards_being_good_in_both_lists():
    assert mix([["x", "y", "z"], ["y", "x", "w"]])[:2] == ["x", "y"]
    assert mix([["x", "y"], ["z", "y"]])[0] == "y"


def test_vector_search_without_embeddings_says_so():
    with pytest.raises(ValueError, match="needs embeddings"):
        LocalSearch(CHUNKS).search("storm", "hybrid")


@pytest.mark.parametrize("kind,text,vectors", [("keyword", "q", 0), ("vector", None, 1), ("hybrid", "q", 1)])
def test_azure_gets_the_right_request(settings, kind, text, vectors):
    sent = {}

    def search(**request):
        sent.update(request)
        return [{**CHUNKS[0], "@search.score": 1.0}]

    found = AzureSearch(settings, types.SimpleNamespace(search=search)).search("q", kind, 5, 2024, [0.1, 0.2])
    assert sent["search_text"] == text and len(sent["vector_queries"] or []) == vectors
    assert sent["filter"] == "year eq 2024" and sent["top"] == 5
    assert found == [CHUNKS[0]]
