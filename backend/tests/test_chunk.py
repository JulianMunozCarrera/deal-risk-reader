from app.chunk import chunk_page, chunk_report


def text(words, kind="text", lead=""):
    return {"kind": kind, "text": words, "lead": lead}


def test_nothing_is_lost():
    blocks = [text(f"Paragraph {n}. " + "word " * 40) for n in range(12)]
    joined = "\n".join(chunk_page(blocks, size=600, overlap=50))
    assert all(f"Paragraph {n}." in joined for n in range(12))


def test_pieces_stay_under_the_size():
    blocks = [text(f"Paragraph {n}. " + "word " * 30) for n in range(12)]
    assert max(len(p) for p in chunk_page(blocks, size=500)) <= 500


def test_short_last_paragraph_is_repeated_in_the_next_piece():
    pieces = chunk_page([text("a" * 300), text("the bridge"), text("b" * 300)], size=330, overlap=50)
    assert len(pieces) == 2 and all("the bridge" in p for p in pieces)


def test_the_repeat_never_becomes_a_piece_of_its_own():
    pieces = chunk_page([text("a" * 300), text("the bridge")], size=330, overlap=50)
    assert len(pieces) == 1


def test_table_is_one_whole_piece():
    table = "row | 1\n" * 400
    pieces = chunk_page([text("before"), text(table, "table"), text("after")], size=500)
    assert pieces == ["before", table, "after"]


def test_very_long_paragraph_is_cut_at_sentences():
    pieces = chunk_page([text("This is one sentence. " * 100)], size=400)
    assert len(pieces) > 1 and all(p.endswith(".") for p in pieces)


def test_every_piece_knows_its_page_and_section():
    report = {
        "company": "Test",
        "year": 2025,
        "pages": [
            {"page": 7, "blocks": [text("Cyber", "heading"), text("Hackers are a risk.")]},
            {"page": 8, "blocks": [text("This goes on from the page before.")]},
            {"page": 9, "blocks": [text("Debt We owe money.", lead="Debt")]},
        ],
    }
    chunks = chunk_report(report)
    assert [(c["page"], c["section"]) for c in chunks] == [(7, "Cyber"), (8, "Cyber"), (9, "Debt")]
    assert len({c["id"] for c in chunks}) == 3
