import importlib

import pytest
from conftest import FakeClient
from fastapi.testclient import TestClient

from app.answer import Answer, Citation, Claim

TEXT = "Hackers could attack our systems and steal data."
CHUNKS = [
    {"id": "a", "company": "Loblaw", "year": 2025, "page": 60, "section": "Cyber", "text": TEXT},
    {
        "id": "b",
        "company": "Loblaw",
        "year": 2024,
        "page": 59,
        "section": "Debt",
        "text": "We owe a lot of money.",
    },
]
EXAMPLE = {
    "question": "What about fire?",
    "year": 2025,
    "result": {"found": True, "claims": [], "dropped": 0},
}


@pytest.fixture
def site(tmp_path, monkeypatch, settings):
    from app import main, store
    from app.history import History
    from app.limits import Limits
    from app.search import LocalSearch

    importlib.reload(main)
    monkeypatch.setattr(store, "OUT", tmp_path)
    store.save("examples.json", [EXAMPLE])
    store.save("compare.json", {"rows": []})
    with TestClient(main.app) as browser:
        state = main.app.state
        state.settings, state.client = settings, None
        state.search = LocalSearch(CHUNKS)
        state.history = History(settings, tmp_path / "history.db")
        state.limits = Limits(settings.visitor_limit, settings.daily_limit)
        yield browser, state


def ask(browser, question="Can hackers attack?", **more):
    return browser.post("/api/ask", json={"question": question, "year": 2025, "kind": "keyword", **more})


def with_model(state):
    quote = Citation(page=60, quote="Hackers could attack our systems")
    state.client = FakeClient(Answer(found=True, claims=[Claim(text="Yes.", citations=[quote])]))


def test_without_keys_it_shows_passages_and_no_answer(site):
    reply = ask(site[0]).json()
    assert reply["mode"] == "passages" and reply["passages"][0]["page"] == 60 and reply["claims"] == []


def test_with_a_model_it_answers_and_saves(site):
    browser, state = site
    with_model(state)
    reply = ask(browser).json()
    assert reply["claims"][0]["citations"][0]["page"] == 60
    assert state.history.count_today() == 1


def test_a_question_can_not_become_sql(site):
    browser, state = site
    with_model(state)
    assert ask(browser, "x'); DROP TABLE history; --").status_code == 200
    assert state.history.count_today() == 1


def test_visitor_limit_then_examples_still_work(site):
    browser, state = site
    with_model(state)
    codes = [ask(browser, f"can hackers attack {n}").status_code for n in range(4)]
    assert codes == [200, 200, 200, 429]
    assert ask(browser, " what about FIRE ").json()["saved"] is True
    assert len(state.client.sent) == 3  # the example and the blocked one cost nothing


def test_daily_limit_counts_everybody(site):
    browser, state = site
    with_model(state)
    codes = [
        browser.post(
            "/api/ask",
            json={"question": f"hackers {n}", "year": 2025, "kind": "keyword"},
            headers={"x-forwarded-for": f"10.0.0.{n}"},
        ).status_code
        for n in range(6)
    ]
    assert codes == [200] * 5 + [429]


def test_faking_the_address_does_not_help(site):
    browser, state = site
    with_model(state)
    codes = [
        browser.post(
            "/api/ask",
            json={"question": f"hackers {n}", "year": 2025, "kind": "keyword"},
            headers={"x-forwarded-for": f"1.2.3.{n}, 9.9.9.9:5555"},
        ).status_code
        for n in range(4)
    ]
    assert codes[-1] == 429


def test_a_broken_model_gives_a_clear_message_and_no_details(site):
    browser, state = site

    def broken(data):
        raise RuntimeError("secret internal detail")

    state.client = FakeClient(broken)
    reply = ask(browser)
    assert reply.status_code == 502 and "secret" not in reply.text


@pytest.mark.parametrize("body", [{"question": "x"}, {"question": "a" * 301}, {"kind": "magic"}])
def test_bad_input_is_refused(site, body):
    assert ask(site[0], **body).status_code == 422


def test_pdf_is_only_for_our_own_reports(site):
    assert site[0].get("/api/pdf/1999").status_code == 404
    assert site[0].get("/api/pdf/..%2F..%2F.env").status_code in (404, 422)
