"""Saves every question: answer, pages, time and cost.

Uses Azure SQL when there is a connection string, and a small local file when not.
Values are always sent apart from the SQL text (the ? marks), so a question can
never turn into a command.
"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime

CREATE_SQLITE = """CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, asked_at TEXT NOT NULL, question TEXT NOT NULL,
    year INTEGER, found INTEGER NOT NULL, answer TEXT NOT NULL, pages TEXT NOT NULL,
    seconds REAL NOT NULL, dollars REAL)"""

CREATE_AZURE = """IF OBJECT_ID('history') IS NULL CREATE TABLE history (
    id INT IDENTITY PRIMARY KEY, asked_at NVARCHAR(40) NOT NULL, question NVARCHAR(500) NOT NULL,
    year INT, found INT NOT NULL, answer NVARCHAR(MAX) NOT NULL, pages NVARCHAR(400) NOT NULL,
    seconds FLOAT NOT NULL, dollars FLOAT)"""


class History:
    def __init__(self, settings, path):
        self.azure = settings.sql
        self.path = path
        self.lock = threading.Lock()
        self.ready = False

    @contextmanager
    def _open(self):
        with self.lock:
            if self.azure:
                import mssql_python

                link = mssql_python.connect(self.azure)
            else:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                link = sqlite3.connect(self.path)
            try:
                cursor = link.cursor()
                if not self.ready:
                    cursor.execute(CREATE_AZURE if self.azure else CREATE_SQLITE)
                    self.ready = True
                yield cursor
                link.commit()
            finally:
                link.close()

    def save(self, question, year, result, seconds, dollars):
        pages = sorted({c["page"] for claim in result["claims"] for c in claim["citations"]})
        row = (
            datetime.now(UTC).isoformat(timespec="seconds"),
            question,
            year,
            int(result["found"]),
            " ".join(claim["text"] for claim in result["claims"]),
            json.dumps(pages),
            round(seconds, 2),
            dollars,
        )
        with self._open() as cursor:
            cursor.execute(
                "INSERT INTO history (asked_at, question, year, found, answer, pages, seconds, dollars) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )

    def count_today(self):
        with self._open() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM history WHERE asked_at >= ?", (f"{datetime.now(UTC):%Y-%m-%d}",)
            )
            return cursor.fetchone()[0]
