import csv
import os
from pathlib import Path

from app.scripts.seed_categories import DEFAULT_CATEGORIES, DEFAULT_RULES
from app.services.parser_registry import registry

ROOT_DIR = Path(__file__).resolve().parent.parent
STATEMENTS_DIR = ROOT_DIR / "statements"
EXPORTS_DIR = ROOT_DIR / "exports"

SOURCE_DIRS = {
    "hdfc_cc": "hdfc_cc",
    "hdfc_bank": "hdfc_bank",
    "sbi_bank": "sbi_bank",
    "kotak_bank": "kotak_bank",
}


def keyword_categorize(description: str, counterparty: str | None = None) -> str | None:
    haystacks = [text.lower() for text in (counterparty, description) if text]
    for category_name, keywords in DEFAULT_RULES.items():
        if any(keyword in haystack for haystack in haystacks for keyword in keywords):
            return category_name
    return None


def password_for(source_type: str) -> str | None:
    env_name = f"{source_type.upper()}_PASSWORD"
    return os.getenv(env_name)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def export_csvs() -> None:
    cc_rows: list[dict[str, object]] = []
    bank_rows: list[dict[str, object]] = []

    for source_type, folder_name in SOURCE_DIRS.items():
        directory = STATEMENTS_DIR / folder_name
        if not directory.exists():
            continue

        parser = registry.get(source_type)
        for pdf_path in sorted(directory.glob("*.pdf")):
            result = parser.parse(pdf_path, password=password_for(source_type))
            for transaction in result.transactions:
                category_name = keyword_categorize(
                    transaction.description, transaction.counterparty
                )
                base_row = {
                    "date": transaction.date.isoformat(),
                    "description": transaction.description,
                    "amount": transaction.amount,
                    "is_credit": transaction.is_credit,
                    "transaction_type": transaction.transaction_type,
                    "payment_method": transaction.payment_method,
                    "holder_name": transaction.card_holder,
                    "counterparty": transaction.counterparty,
                    "reference_number": transaction.reference_number,
                    "balance_after": transaction.balance_after,
                    "category_name": category_name,
                    "source_file": pdf_path.name,
                }
                if source_type == "hdfc_cc":
                    cc_rows.append(
                        {
                            **base_row,
                            "section": transaction.section,
                        }
                    )
                else:
                    bank_rows.append(
                        {
                            **base_row,
                            "bank_name": source_type.split("_")[0].upper(),
                        }
                    )

    write_csv(
        EXPORTS_DIR / "cc_transactions.csv",
        [
            "date",
            "description",
            "amount",
            "is_credit",
            "transaction_type",
            "payment_method",
            "holder_name",
            "section",
            "counterparty",
            "reference_number",
            "balance_after",
            "category_name",
            "source_file",
        ],
        cc_rows,
    )
    write_csv(
        EXPORTS_DIR / "bank_transactions.csv",
        [
            "date",
            "description",
            "amount",
            "is_credit",
            "transaction_type",
            "payment_method",
            "holder_name",
            "bank_name",
            "counterparty",
            "reference_number",
            "balance_after",
            "category_name",
            "source_file",
        ],
        bank_rows,
    )
    write_csv(
        EXPORTS_DIR / "categories.csv",
        ["name", "icon"],
        [{"name": name, "icon": icon} for name, icon in DEFAULT_CATEGORIES],
    )
    write_csv(
        EXPORTS_DIR / "category_rules.csv",
        ["keyword", "category_name"],
        [
            {"keyword": keyword, "category_name": category_name}
            for category_name, keywords in DEFAULT_RULES.items()
            for keyword in keywords
        ],
    )


if __name__ == "__main__":
    export_csvs()
