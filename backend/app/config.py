"""Reads settings from .env. Nothing else in the project touches the environment."""

import os
import pathlib
from dataclasses import dataclass, field

from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATA = pathlib.Path(os.getenv("DATA_DIR") or ROOT / "data")


def _text(name, default=""):
    return field(default_factory=lambda: os.getenv(name, default).strip())


def _price(name):
    return field(default_factory=lambda: float(os.getenv(name) or 0))


def _count(name, default):
    return field(default_factory=lambda: int(os.getenv(name) or default))


@dataclass(frozen=True)
class Settings:
    # repr is off for the keys, so printing the settings can never print a key
    openai_endpoint: str = _text("AZURE_OPENAI_ENDPOINT")
    openai_key: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_KEY", "").strip(), repr=False)
    chat: str = _text("AZURE_OPENAI_CHAT_DEPLOYMENT")
    embed: str = _text("AZURE_OPENAI_EMBED_DEPLOYMENT")
    search_endpoint: str = _text("AZURE_SEARCH_ENDPOINT")
    search_key: str = field(default_factory=lambda: os.getenv("AZURE_SEARCH_KEY", "").strip(), repr=False)
    search_index: str = _text("AZURE_SEARCH_INDEX", "reports")
    docintel_endpoint: str = _text("AZURE_DOCINTEL_ENDPOINT")
    docintel_key: str = field(default_factory=lambda: os.getenv("AZURE_DOCINTEL_KEY", "").strip(), repr=False)
    sql: str = field(default_factory=lambda: os.getenv("AZURE_SQL_CONNECTION", "").strip(), repr=False)
    price_in: float = _price("PRICE_CHAT_IN")
    price_out: float = _price("PRICE_CHAT_OUT")
    price_embed: float = _price("PRICE_EMBED")
    visitor_limit: int = _count("VISITOR_LIMIT_PER_HOUR", 10)
    daily_limit: int = _count("DAILY_LIMIT", 100)

    @property
    def has_openai(self):
        return bool(self.openai_endpoint and self.openai_key and self.chat and self.embed)

    @property
    def has_search(self):
        return bool(self.search_endpoint and self.search_key)

    @property
    def has_docintel(self):
        return bool(self.docintel_endpoint and self.docintel_key)


def openai_client(settings):
    """Azure OpenAI through its v1 address. The normal OpenAI client works with it."""
    from openai import OpenAI

    base = settings.openai_endpoint.rstrip("/") + "/openai/v1/"
    return OpenAI(base_url=base, api_key=settings.openai_key, timeout=60, max_retries=2)
