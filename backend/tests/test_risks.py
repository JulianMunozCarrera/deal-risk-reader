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
        type="debt", seriousness="3", reason="It owes money.", quote="we owe more than anyone else"
    )
    debt = risk("Debt", 3, "We owe a lot of money to our banks.")
    assert risks.score_risk(debt, FakeClient(reply), settings, model.Usage()) is None
    reply = reply.model_copy(update={"quote": "owe a lot of money to our banks"})
    scored = risks.score_risk(debt, FakeClient(reply), settings, model.Usage())
    assert scored["quote_page"] == 3 and scored["seriousness"] == 3


def test_a_refused_quote_gets_one_second_chance(settings):
    """The first quote skips the middle of the sentence. The second one is exact."""
    debt = risk("Debt", 3, "We owe a lot of money to our banks, which in turn could hurt our results.")
    make = lambda quote: risks.Score(type="debt", seriousness="3", reason="It owes money.", quote=quote)  # noqa: E731
    skipped, exact = "We owe a lot of money, which in turn could hurt", "which in turn could hurt our results"
    replies = [make(skipped), make(exact)]
    client, usage, refused = FakeClient(lambda data: replies.pop(0)), model.Usage(), []
    assert risks.score_risk(debt, client, settings, usage, refused)["quote"] == exact
    assert refused == [{"name": "Debt", "quote": skipped}]
    assert usage.tokens_in == 200, "both calls are paid for, so both are counted"
    # The refused quote is never put in the instructions
    assert skipped not in client.sent[1]["instructions"]

    client = FakeClient(make(skipped))
    assert risks.score_risk(debt, client, settings, usage, refused) is None
    assert len(client.sent) == 2, "two tries, then it gives up"


def test_the_same_text_keeps_its_score():
    score = {
        "type": "debt",
        "seriousness": 4,
        "reason": "x",
        "quote": "we owe a lot of money",
        "quote_page": 3,
    }
    old = {**risk("Debt", 3, "In 2024 we owe a lot of money to our banks."), "score": score}
    moved = risk("Debt", 5, "In 2025 we owe a lot of money to our banks.")
    assert risks.same_score(old, moved) == {**score, "quote_page": 5}, "only the date and the page moved"
    edited = risk("Debt", 5, "In 2025 we owe a lot of money to our new banks.")
    assert risks.same_score(old, edited) is None, "one new word means it is scored again"
    assert risks.same_score({**old, "score": None}, moved) is None


UNSUPPORTED = {
    "minimum",
    "maximum",
    "multipleOf",
    "minLength",
    "maxLength",
    "pattern",
    "format",
    "minItems",
    "maxItems",
}


def test_answer_shapes_only_use_what_azure_supports():
    from app.answer import Answer

    def keys(thing):
        if isinstance(thing, dict):
            return set(thing) | {k for value in thing.values() for k in keys(value)}
        return {k for item in thing for k in keys(item)} if isinstance(thing, list) else set()

    for shape in (Answer, risks.Score, risks.Change):
        assert not keys(shape.model_json_schema()) & UNSUPPORTED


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
