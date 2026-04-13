"""Seed the normalized ledger with categories, rules, and optional exports."""

import csv
from pathlib import Path

from app.database import Base, SessionLocal, engine
from app.models.account import Account
from app.models.category import Category, CategoryRule
from app.models.transaction import Transaction
from app.models.upload import Upload
from app.scripts.seed_categories import seed_default_categories

# Temporary bootstrap until alembic-driven setup is fully wired into scripts.
Base.metadata.create_all(bind=engine)

ROOT_DIR = Path(__file__).resolve().parent.parent
EXPORTS_DIR = ROOT_DIR / "exports"


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _seed_defaults(db):
    seed_default_categories(db)


def _seed_from_exports(db):
    accounts_rows = _read_csv(EXPORTS_DIR / "accounts.csv")
    categories_rows = _read_csv(EXPORTS_DIR / "categories.csv")
    rules_rows = _read_csv(EXPORTS_DIR / "category_rules.csv")
    cc_rows = _read_csv(EXPORTS_DIR / "cc_transactions.csv")
    bank_rows = _read_csv(EXPORTS_DIR / "bank_transactions.csv")
    if not any([accounts_rows, categories_rows, rules_rows, cc_rows, bank_rows]):
        _seed_defaults(db)
        return

    db.query(Transaction).delete()
    db.query(Upload).delete()
    db.query(CategoryRule).delete()
    db.query(Category).delete()
    db.query(Account).delete()
    db.flush()

    account_map = {}
    for row in accounts_rows:
        account = Account(
            holder_name=row["holder_name"],
            account_type=row["account_type"],
            bank_name=row["bank_name"],
            account_identifier=row.get("account_identifier") or None,
            label=row.get("label") or None,
        )
        db.add(account)
        db.flush()
        account_map[(account.holder_name, account.bank_name, account.account_type)] = account.id

    category_map = {}
    for row in categories_rows:
        category = Category(name=row["name"], icon=row.get("icon") or None)
        db.add(category)
        db.flush()
        category_map[category.name] = category.id

    for row in rules_rows:
        category_id = category_map.get(row["category_name"])
        if category_id is not None:
            db.add(CategoryRule(keyword=row["keyword"], category_id=category_id))

    upload_map = {}

    def ensure_upload(source_file: str, source_type: str):
        upload = upload_map.get(source_file)
        if upload is not None:
            return upload
        upload = Upload(
            filename=source_file,
            file_hash=f"seed-{source_type}-{source_file}",
            source_type=source_type,
            transaction_count=0,
        )
        db.add(upload)
        db.flush()
        upload_map[source_file] = upload
        return upload

    for row in cc_rows:
        upload = ensure_upload(row["source_file"], "hdfc_cc")
        account_id = account_map.get((row["holder_name"], "HDFC", "credit_card"))
        db.add(
            Transaction(
                date=row["date"],
                description=row["description"],
                amount=row["amount"],
                is_credit=row["is_credit"].lower() == "true",
                transaction_type=row["transaction_type"] or "spend",
                payment_method=row.get("payment_method") or None,
                account_id=account_id,
                category_id=category_map.get(row.get("category_name") or ""),
                section=row.get("section") or None,
                counterparty=row.get("counterparty") or None,
                reference_number=row.get("reference_number") or None,
                balance_after=row.get("balance_after") or None,
                upload_id=upload.id,
            )
        )
        upload.transaction_count = (upload.transaction_count or 0) + 1

    for row in bank_rows:
        source_type = f"{row['bank_name'].lower()}_bank"
        upload = ensure_upload(row["source_file"], source_type)
        account_id = account_map.get((row["holder_name"], row["bank_name"], "savings"))
        db.add(
            Transaction(
                date=row["date"],
                description=row["description"],
                amount=row["amount"],
                is_credit=row["is_credit"].lower() == "true",
                transaction_type=row["transaction_type"] or "spend",
                payment_method=row.get("payment_method") or None,
                account_id=account_id,
                category_id=category_map.get(row.get("category_name") or ""),
                section="bank",
                counterparty=row.get("counterparty") or None,
                reference_number=row.get("reference_number") or None,
                balance_after=row.get("balance_after") or None,
                upload_id=upload.id,
            )
        )
        upload.transaction_count = (upload.transaction_count or 0) + 1


def seed():
    db = SessionLocal()
    try:
        _seed_from_exports(db)

        db.commit()
        print("Seed data loaded successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
