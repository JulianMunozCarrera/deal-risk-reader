"""The API. Every answer that costs money goes through the limits first."""

import logging
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import model, store
from .answer import answer
from .config import DATA, ROOT, Settings, openai_client
from .history import History
from .limits import Limits

log = logging.getLogger("deal-risk-reader")
STATIC = ROOT / "backend" / "static"


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    year: int
    kind: Literal["keyword", "vector", "hybrid"] = "hybrid"


@asynccontextmanager
async def start(app):
    settings = Settings()
    state = app.state
    state.settings = settings
    state.client = openai_client(settings) if settings.has_openai else None
    state.search = store.searcher(settings)
    state.history = History(settings, DATA / "history.db")
    state.limits = Limits(settings.visitor_limit, settings.daily_limit)
    try:
        state.limits.start_from(state.history.count_today())
    except Exception:
        log.exception("Could not read the history. Counting from zero.")
    yield


app = FastAPI(title="Deal Risk Reader", lifespan=start, docs_url="/api/docs", openapi_url="/api/openapi.json")


def visitor(request):
    """App Service adds the real address at the END of this list. The start can be faked."""
    forwarded = request.headers.get("x-forwarded-for", "")
    last = forwarded.split(",")[-1].strip()
    return last.rsplit(":", 1)[0] if last.count(":") == 1 else last or request.client.host


def same_question(a, b):
    return " ".join(a.lower().split()).rstrip(" ?") == " ".join(b.lower().split()).rstrip(" ?")


@app.get("/api/info")
def info(request: Request):
    """What the page needs to draw itself."""
    return {
        "reports": [{k: r[k] for k in ("company", "year", "url")} for r in store.reports()],
        "can_answer": request.app.state.client is not None,
        "examples": store.load("examples.json", []),
    }


@app.post("/api/ask")
def ask(body: Question, request: Request):
    state = request.app.state
    for example in store.load("examples.json", []):
        if example["year"] == body.year and same_question(example["question"], body.question):
            return {**example["result"], "saved": True}
    if state.search is None:
        raise HTTPException(503, "The reports are not loaded yet. Run scripts/build.py first.")

    if state.client is None:
        # No key: be useful and honest. Show the closest pieces, and no made up answer.
        found = state.search.search(body.question, "keyword", 5, body.year)
        return {"mode": "passages", "passages": found, "found": bool(found), "claims": [], "dropped": 0}

    blocked = state.limits.allow(visitor(request))
    if blocked:
        raise HTTPException(429, blocked)
    began, usage = time.perf_counter(), model.Usage()
    try:
        vector = None
        if body.kind != "keyword":
            vector = model.embed(state.client, state.settings, [body.question], usage)[0]
        chunks = state.search.search(body.question, body.kind, 5, body.year, vector)
        result = answer(body.question, chunks, state.client, state.settings, usage)
    except Exception as error:
        log.exception("A question failed")
        raise HTTPException(502, "The answer service did not respond. Please try again.") from error
    seconds, dollars = time.perf_counter() - began, usage.dollars(state.settings)
    try:
        state.history.save(body.question, body.year, result, seconds, dollars)
    except Exception:
        log.exception("Could not save to the history")
    return {**result, "mode": "answer", "seconds": round(seconds, 1), "dollars": dollars}


@app.get("/api/scorecard/{year}")
def scorecard(year: int):
    found = store.load(f"risks_{year}.json")
    if found is None:
        raise HTTPException(404, "There is no scorecard for that year.")
    return found


@app.get("/api/compare")
def compare():
    found = store.load("compare.json")
    if found is None:
        raise HTTPException(404, "The comparison is not built yet.")
    return found


@app.get("/api/pdf/{year}")
def pdf(year: int):
    """Only files from our own list. The visitor never names a file."""
    report = next((r for r in store.reports() if r["year"] == year), None)
    path = DATA / "reports" / report["file"] if report else None
    if path is None or not path.exists():
        raise HTTPException(404, "That report is not on this server.")
    return FileResponse(
        path, media_type="application/pdf", headers={"Cache-Control": "public, max-age=86400"}
    )


if STATIC.exists():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="site")
