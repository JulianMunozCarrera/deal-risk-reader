"""Asks for the three Azure keys and saves them in .env. Never shows them on the screen.

    python3 scripts/set_keys.py

Press Enter on an empty line to keep the key that is already saved.
"""

import getpass
import pathlib

ENV = pathlib.Path(__file__).resolve().parent.parent / ".env"
KEYS = {
    "AZURE_OPENAI_KEY": "1 of 3. AI models (deal-risk in ai.azure.com)",
    "AZURE_SEARCH_KEY": "2 of 3. Search tool",
    "AZURE_DOCINTEL_KEY": "3 of 3. PDF reader",
}


def put(text, name, value):
    """Change one line of the file and leave every other line alone."""
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if line.startswith(f"{name}="):
            lines[number] = f"{name}={value}"
            return "\n".join(lines) + "\n"
    return "\n".join([*lines, f"{name}={value}"]) + "\n"


def main():
    start = ENV if ENV.exists() else ENV.with_name(".env.example")
    text = start.read_text()
    print("Paste each key and press Enter. Nothing will show while you paste. That is normal.\n")
    for name, label in KEYS.items():
        value = getpass.getpass(f"{label}: ").strip()
        if value.startswith("http"):
            raise SystemExit("That is a web address, not a key. Run this again and copy the key.")
        if value:
            text = put(text, name, value)
            print(f"   saved ({len(value)} characters)")
    ENV.write_text(text)
    ENV.chmod(0o600)  # only you can open it
    print("\nDone. The keys are in .env, which never goes to GitHub.")


if __name__ == "__main__":
    main()
