import pytest
from conftest import FakeClient, make_pdf

from app import model, risks
from app.read_pdf import read_local

LONG = "Our stores could lose customers to other shops. Prices may have to fall. We could earn less money."


def part(page, text):
    return {"page": page, "text": text}


def risk(name, page, *parts):
    return {"name": name, "page": page, "parts": [part(page, p) if isinstance(p, str) else p for p in parts]}


def label(rows):
    return {row["name"]: row["label"] for row in rows}


def test_finds_named_risks_between_two_headings(tmp_path):
    path = make_pdf(
        tmp_path / "r.pdf",
        [
            [("heading", "1. Sales"), ("risk", "Not a risk", "This comes before the start.")],
            [
                ("heading", "2. Risks"),
                ("risk", "Cyber", "Hackers could attack us."),
                ("text", "It is serious."),
            ],
            [
                ("heading", "2.1 Money"),
                ("text", "This is only an introduction."),
                ("risk", "Debt", "We owe a lot."),
            ],
            [("heading", "3. People"), ("risk", "Not a risk", "This comes after the end.")],
        ],
    )
    found = risks.list_risks({"pages": read_local(path, 1, 4)}, "2. Risks", "3. People")
    assert [(r["name"], r["page"]) for r in found] == [("Cyber", 2), ("Debt", 3)]
    assert [p["text"] for p in found[0]["parts"]] == ["Hackers could attack us.", "It is serious."]


def test_wrong_start_heading_is_an_error_not_an_empty_list():
    with pytest.raises(ValueError, match="Could not find"):
        risks.list_risks({"pages": []}, "Nope", "End")


def test_the_labels():
    old = [
        risk("Competition", 1, LONG),
        risk("Cyber", 2, "Hackers could attack our systems in 2024."),
        risk("Pandemic", 3, "A virus could close every one of our stores."),
        risk("Labour", 4, "Our workers could go on strike this year."),
    ]
    new = [
        risk("Competition", 5, LONG, "A new rival opened many stores near ours."),
        risk("Cyber", 6, "Hackers could attack our systems in 2025."),
        risk("Tariffs", 7, "New taxes at the border could raise our costs."),
        risk("Labour", 8, "Our workers could go on strike next year."),
    ]
    rows = risks.compare(old, new)
    expected = {
        "Competition": "changed",
        "Cyber": "same",
        "Pandemic": "gone",
        "Tariffs": "new",
        "Labour": "reworded",
    }
    assert label(rows) == expected
    changed = next(r for r in rows if r["name"] == "Competition")
    assert (changed["old_page"], changed["new_page"]) == (1, 5)
    assert [s["text"] for s in changed["added"]] == ["A new rival opened many stores near ours."]


def test_a_renamed_risk_is_still_matched():
    rows = risks.compare([risk("Competition", 1, LONG)], [risk("Competitive Landscape", 2, LONG)])
    assert len(rows) == 1 and rows[0]["old_name"] == "Competition" and rows[0]["label"] == "same"


def test_one_old_risk_is_never_matched_twice():
    rows = risks.compare([risk("A", 1, LONG)], [risk("B", 2, LONG), risk("C", 3, LONG)])
    assert sorted(r["label"] for r in rows) == ["new", "same"]


def test_sentence_keeps_its_own_page_when_a_paragraph_crosses_pages():
    crossing = risk(
        "Cyber",
        5,
        part(5, "The first one is here. The second one starts here"),
        part(6, "and ends there. The third one is new."),
    )
    assert [s["page"] for s in risks.sentences(crossing)] == [5, 5, 6]


def test_odd_spaces_in_a_pdf_are_not_a_change():
    rows = risks.compare(
        [risk("A", 1, "As a leading shop we care.")], [risk("A", 2, "A s a leading shop we care.")]
    )
    assert rows[0]["label"] == "same"


def test_score_with_a_fake_quote_is_thrown_away(settings):
    reply = risks.Score(
        type="debt", seriousness=3, reason="It owes money.", quote="we owe more than anyone else"
    )
    debt = risk("Debt", 3, "We owe a lot of money to our banks.")
    assert risks.score_risk(debt, FakeClient(reply), settings, model.Usage()) is None
    reply = reply.model_copy(update={"quote": "owe a lot of money to our banks"})
    assert risks.score_risk(debt, FakeClient(reply), settings, model.Usage())["quote_page"] == 3


def test_better_or_worse_needs_proof_from_both_years(settings):
    old, new = (
        risk("Debt", 1, "We owe a little money today."),
        risk("Debt", 2, "We owe a lot of money today."),
    )
    good = risks.Change(
        direction="worse",
        summary="It owes more.",
        old_quote="We owe a little money today",
        new_quote="We owe a lot of money today",
    )
    assert risks.judge_change(old, new, FakeClient(good), settings, model.Usage())["direction"] == "worse"
    swapped = good.model_copy(update={"old_quote": good.new_quote})
    assert risks.judge_change(old, new, FakeClient(swapped), settings, model.Usage()) is None
