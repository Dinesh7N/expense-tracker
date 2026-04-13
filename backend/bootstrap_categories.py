"""Write default keyword rules to a CSV file for review or import."""

import os
from csv import DictWriter
from pathlib import Path

from app.scripts.seed_categories import DEFAULT_RULES

try:
    from app.services.llm_client import LLMClient
except Exception:  # pragma: no cover - optional at bootstrap time
    LLMClient = None  # type: ignore[assignment]

EXPORTS_DIR = Path(__file__).resolve().parent.parent / "exports"
OUTPUT_PATH = EXPORTS_DIR / "category_rules.csv"


def bootstrap_rules() -> None:
    EXPORTS_DIR.mkdir(exist_ok=True)

    rows = [
        {"keyword": keyword, "category_name": category_name}
        for category_name, keywords in DEFAULT_RULES.items()
        for keyword in sorted(keywords)
    ]
    rows.sort(key=lambda row: (row["category_name"], row["keyword"]))

    llm_enabled = bool(LLMClient) and LLMClient().is_enabled() and os.getenv("BOOTSTRAP_MERCHANTS")
    if llm_enabled and LLMClient is not None:
        merchants = [
            item.strip() for item in os.getenv("BOOTSTRAP_MERCHANTS", "").split(",") if item.strip()
        ]
        if merchants:
            inferred = LLMClient().categorize(merchants, sorted(DEFAULT_RULES))
            for merchant, category_name in inferred.items():
                rows.append({"keyword": merchant.lower(), "category_name": category_name})

    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = DictWriter(handle, fieldnames=["keyword", "category_name"])
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: (row["category_name"], row["keyword"])))

    print(f"Wrote {len(rows)} rules to {OUTPUT_PATH}")


if __name__ == "__main__":
    bootstrap_rules()
