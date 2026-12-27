# Build the demo data

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app import store  # noqa: E402

OUT = ROOT / "frontend" / "demo" / "data"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    reports = [{k: r[k] for k in ("company", "year", "url")} for r in store.reports()]
    files = {
        "info.json": {"reports": reports, "can_answer": False, "examples": []},
        "compare.json": store.load("compare.json"),
    }
    for report in reports:
        card = store.load(f"risks_{report['year']}.json")
        risks = [{k: r[k] for k in ("name", "page", "score") if k in r} for r in card["risks"]]
        files[f"risks_{report['year']}.json"] = {**card, "risks": risks}
    for name, value in files.items():
        (OUT / name).write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
        print(f"saved {name}")


if __name__ == "__main__":
    main()
