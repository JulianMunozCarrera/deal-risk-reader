# Save the Azure keys in .env without showing them

import getpass
import pathlib

ENV = pathlib.Path(__file__).resolve().parent.parent / ".env"
KEYS = {
    "AZURE_OPENAI_KEY": "1 of 3. AI models (deal-risk in ai.azure.com)",
    "AZURE_SEARCH_KEY": "2 of 3. Search tool",
    "AZURE_DOCINTEL_KEY": "3 of 3. PDF reader",
}


# Update one line in .env
def put(text, name, value):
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
    ENV.chmod(0o600)  # owner only
    print("\nDone. The keys are in .env, which never goes to GitHub.")


if __name__ == "__main__":
    main()
