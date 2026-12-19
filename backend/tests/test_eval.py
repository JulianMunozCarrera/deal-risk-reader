import importlib.util
import pathlib

import pytest
from conftest import FakeClient

from app.answer import Answer, Citation, Claim
from app.search import LocalSearch

PATH = pathlib.Path(__file__).resolve().parents[2] / "eval" / "run_eval.py"
spec = importlib.util.spec_from_file_location("run_eval", PATH)
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)

CHUNKS = [
    {
        "id": "a",
        "company": "T",
        "year": 2025,
        "page": 3,
        "section": "Cyber",
        "text": "Hackers could attack our systems.",
    },
    {
        "id": "b",
        "company": "T",
        "year": 2025,
        "page": 9,
        "section": "Debt",
        "text": "We owe a lot of money to banks.",
    },
]
QUESTIONS = [
    {"id": 1, "year": 2025, "question": "Can hackers attack?", "answer": "Yes", "pages": [3]},
    {"id": 2, "year": 2025, "question": "Who do we owe money?", "answer": "Banks", "pages": [4]},
    {"id": 3, "year": 2025, "question": "Are hackers from Mars?", "answer": None, "pages": []},
]


def reply(data):
    if "Mars" in data["question"]:
        return Answer(found=False, claims=[])
    page = data["passages"][0]
    return Answer(
        found=True, claims=[Claim(text="Yes.", citations=[Citation(page=page["page"], quote=page["text"])])]
    )


def test_scores_are_counted_right(settings):
    rows = run_eval.ask_all(QUESTIONS, ["keyword"], LocalSearch(CHUNKS), FakeClient(reply), settings)
    assert [r["right_page_found"] for r in rows] == [1, 0, ""]
    assert [r["cited_right_page"] for r in rows] == [1, 0, ""]
    assert rows[2]["right"] == "y"  # it said "not found", and that was correct
    rows[0]["right"], rows[1]["right"] = "y", "n"
    made = run_eval.table(rows)
    assert "| Right page in the top 5 | 50% (2) |" in made
    assert "| Answer is right (graded by hand) | 50% (2) |" in made
    assert '| Said "not found" when it should | 100% (1) |' in made


def test_works_without_keys(settings):
    rows = run_eval.ask_all(QUESTIONS, ["keyword"], LocalSearch(CHUNKS), None, settings)
    assert "| Answer is right (graded by hand) | - |" in run_eval.table(rows)


def test_half_filled_question_is_refused(tmp_path):
    path = tmp_path / "q.jsonl"
    path.write_text('{"id": 1, "year": 2025, "question": "x", "answer": "y", "pages": []}')
    with pytest.raises(SystemExit, match="Question 1"):
        run_eval.load_questions(path)
