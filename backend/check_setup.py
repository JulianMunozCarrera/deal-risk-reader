"""One tiny call to each Azure service. Prints OK, or what to fix. Never prints a key.

python backend/check_setup.py
"""

import io
import sys

from app.config import Settings, openai_client


def check_openai(settings):
    if not settings.has_openai:
        return "not set up in .env yet"
    client = openai_client(settings)
    client.responses.create(model=settings.chat, input="Say OK", max_output_tokens=200, store=False)
    client.embeddings.create(model=settings.embed, input="hello")
    return None


def check_search(settings):
    if not settings.has_search:
        return "not set up in .env yet"
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents.indexes import SearchIndexClient

    list(
        SearchIndexClient(
            settings.search_endpoint, AzureKeyCredential(settings.search_key)
        ).list_index_names()
    )
    return None


def check_docintel(settings):
    """Sends one tiny page. It uses 1 of the 500 free pages of the month."""
    if not settings.has_docintel:
        return "not set up in .env yet"
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.core.credentials import AzureKeyCredential
    from reportlab.pdfgen.canvas import Canvas

    page = io.BytesIO()
    canvas = Canvas(page)
    canvas.drawString(72, 720, "Hello from Deal Risk Reader")
    canvas.save()
    page.seek(0)
    client = DocumentIntelligenceClient(settings.docintel_endpoint, AzureKeyCredential(settings.docintel_key))
    text = client.begin_analyze_document("prebuilt-layout", page).result().content
    return None if "Hello" in text else "it answered, but did not read the page"


def main():
    settings = Settings()
    checks = {
        "Azure OpenAI": check_openai,
        "AI Search": check_search,
        "Document Intelligence": check_docintel,
    }
    good = True
    for name, check in checks.items():
        try:
            problem = check(settings)
        except Exception as error:
            problem = f"{type(error).__name__}: {str(error)[:200]}"
        good = good and problem is None
        print(f"{'OK  ' if problem is None else 'FIX '} {name}{'' if problem is None else ': ' + problem}")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
