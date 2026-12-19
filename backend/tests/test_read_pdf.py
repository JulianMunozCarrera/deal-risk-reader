import types

import pytest
from conftest import make_pdf

from app.read_pdf import blocks_from_azure, read_local, read_with_azure, real_page, split_pdf, tidy


def test_real_page_gives_every_page_once_and_in_order():
    pages = [real_page(split, inside) for split in range(1, 11) for inside in (1, 2)]
    assert pages == list(range(1, 21))


def test_real_page_when_we_start_in_the_middle():
    assert real_page(1, 1, first_page=59) == 59
    assert real_page(7, 1, first_page=59) == 71


@pytest.mark.parametrize("split,inside", [(0, 1), (1, 0), (1, 3)])
def test_real_page_refuses_impossible_pages(split, inside):
    with pytest.raises(ValueError):
        real_page(split, inside)


def test_tidy_joins_cut_words():
    assert tidy("bad\u00ad\nly cut") == "badly cut"
    assert tidy("in-\nstore  sales\n today") == "in-store sales today"


@pytest.fixture
def five_pages(tmp_path):
    pages = [[("risk", f"Risk {n}", f"This is the story of page number {n}.")] for n in range(1, 6)]
    return make_pdf(tmp_path / "five.pdf", pages)


def test_local_reader_keeps_pages_and_bold_names(five_pages):
    pages = read_local(five_pages, 2, 4)
    assert [p["page"] for p in pages] == [2, 3, 4]
    block = pages[0]["blocks"][0]
    assert block["lead"] == "Risk 2" and "page number 2" in block["text"]


def test_split_sizes(five_pages):
    from io import BytesIO

    from pypdf import PdfReader

    sizes = [len(PdfReader(BytesIO(body)).pages) for _, body in split_pdf(five_pages, 1, 99)]
    assert sizes == [2, 2, 1]


class FakeAzure:
    """Answers like Document Intelligence, by reading the small PDF it was sent."""

    def __init__(self):
        self.calls = 0

    def begin_analyze_document(self, kind, body):
        from pypdf import PdfReader

        assert kind == "prebuilt-layout"
        self.calls += 1
        paragraphs = [
            {"content": page.extract_text(), "boundingRegions": [{"pageNumber": n}], "spans": [{"offset": n}]}
            for n, page in enumerate(PdfReader(body).pages, start=1)
        ]
        result = types.SimpleNamespace(as_dict=lambda: {"paragraphs": paragraphs, "tables": []})
        return types.SimpleNamespace(result=lambda: result)


def test_azure_reader_puts_pages_back_and_never_pays_twice(five_pages, tmp_path, settings):
    client = FakeAzure()
    for _ in range(2):
        pages = read_with_azure(five_pages, 2, 5, settings, tmp_path / "cache", client, wait=0)
    assert client.calls == 2  # four pages, two at a time, and nothing on the second run
    assert [p["page"] for p in pages] == [2, 3, 4, 5]
    for page in pages:
        assert f"page number {page['page']}" in page["blocks"][0]["text"]


def test_azure_tables_stay_whole_and_are_not_read_twice():
    cell = lambda r, c, t: {"rowIndex": r, "columnIndex": c, "content": t}  # noqa: E731
    result = {
        "tables": [
            {
                "rowCount": 2,
                "columnCount": 2,
                "cells": [cell(0, 0, "Year"), cell(0, 1, "Debt"), cell(1, 0, "2025"), cell(1, 1, "10")],
                "spans": [{"offset": 10, "length": 20}],
                "boundingRegions": [{"pageNumber": 1}],
            }
        ],
        "paragraphs": [
            {"content": "Before", "spans": [{"offset": 0}], "boundingRegions": [{"pageNumber": 1}]},
            {"content": "Year", "spans": [{"offset": 11}], "boundingRegions": [{"pageNumber": 1}]},
            {"content": "Page 1", "role": "pageFooter", "spans": [{"offset": 40}]},
        ],
    }
    blocks = blocks_from_azure(result)[1]
    assert [b["kind"] for b in blocks] == ["text", "table"]
    assert blocks[1]["text"] == "Year | Debt\n2025 | 10"
