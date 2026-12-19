"""Download the two annual reports. Needs nothing but Python.

    python3 scripts/get_reports.py

The reports belong to Loblaw, so they are not stored in this repo.
"""

import pathlib
import ssl
import subprocess
import urllib.error
import urllib.request

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "reports"
BASE = (
    "https://dis-prod.assetful.loblaw.ca/content/dam/loblaw-companies-limited/"
    "creative-assets/loblaw-ca/investor-relations-reports/annual/"
)
REPORTS = {
    "loblaw_2024.pdf": BASE + "2024/LCL_2024_AR.pdf",
    "loblaw_2025.pdf": BASE + "2025/LCL_2025%20Annual%20Report.pdf",
}


def fetch(url):
    """Get one file. If Python can not check certificates, use curl instead."""
    agent = "Mozilla/5.0 (student project)"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": agent})
        with urllib.request.urlopen(request, timeout=180) as reply:
            return reply.read()
    except urllib.error.URLError as error:
        if not isinstance(getattr(error, "reason", None), ssl.SSLError):
            raise
        done = subprocess.run(["curl", "-fsSL", "-A", agent, url], check=True, capture_output=True)
        return done.stdout


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    for name, url in REPORTS.items():
        path = DATA / name
        if path.exists():
            print(f"have   {name}")
            continue
        body = fetch(url)
        if not body.startswith(b"%PDF"):
            raise SystemExit(f"{url} did not send a PDF")
        path.write_bytes(body)
        print(f"saved  {name}  ({len(body) // 1024} KB)")
    print("Done.")


if __name__ == "__main__":
    main()
