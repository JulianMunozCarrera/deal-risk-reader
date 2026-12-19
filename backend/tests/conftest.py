import json
import pathlib
import sys
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))


def make_pdf(path, pages):
    """A small PDF. Each page is a list of ("heading" | "risk" | "text", words...)."""
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    style = getSampleStyleSheet()["Normal"]
    story = []
    for number, page in enumerate(pages):
        if number:
            story.append(PageBreak())
        for kind, *text in page:
            if kind == "heading":
                story.append(Paragraph(f"<b>{text[0]}</b>", style))
            elif kind == "risk":
                story.append(Paragraph(f"<b>{text[0]}</b> {text[1]}", style))
            else:
                story.append(Paragraph(text[0], style))
            story.append(Spacer(1, 12))
    SimpleDocTemplate(str(path)).build(story)
    return path


class FakeClient:
    """Stands in for Azure OpenAI. Gives the answer we choose and remembers what it was sent."""

    def __init__(self, reply=None, size=8):
        self.reply, self.size, self.sent = reply, size, []
        self.responses = types.SimpleNamespace(parse=self._parse)
        self.embeddings = types.SimpleNamespace(create=self._embed)

    def _parse(self, **request):
        self.sent.append(request)
        data = json.loads(request["input"])
        parsed = self.reply(data) if callable(self.reply) else self.reply
        usage = types.SimpleNamespace(input_tokens=100, output_tokens=20)
        return types.SimpleNamespace(output_parsed=parsed, usage=usage)

    def _embed(self, model, input):
        def numbers(text):
            found = [1.0] * self.size
            for letter in text.lower():
                found[ord(letter) % self.size] += 1
            return found

        data = [types.SimpleNamespace(index=i, embedding=numbers(t)) for i, t in enumerate(input)]
        return types.SimpleNamespace(data=data, usage=types.SimpleNamespace(total_tokens=5))


@pytest.fixture
def settings():
    from app.config import Settings

    return Settings(
        openai_endpoint="https://example.invalid",
        openai_key="test",
        chat="chat",
        embed="embed",
        search_endpoint="",
        search_key="",
        docintel_endpoint="",
        docintel_key="",
        sql="",
        price_in=1.0,
        price_out=2.0,
        price_embed=0.1,
        visitor_limit=3,
        daily_limit=5,
    )
