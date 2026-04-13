"""Bulk-ingest PDF statements from a directory into the database."""

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy.orm import Session

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency for YAML configs
    yaml = None

from app.database import SessionLocal
from app.models.account import Account
from app.models.category import CategoryRule
from app.models.transaction import Transaction
from app.models.upload import Upload
from app.scripts.seed_categories import seed_default_categories
from app.services.parser_registry import registry

DEFAULT_CONFIG_PATH = Path("config/bulk_ingest.yaml")


def load_config(config_path: str | Path) -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config not found: {path}")
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    if yaml is None:
        raise RuntimeError("PyYAML is required for YAML bulk ingest configs")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ensure_accounts(db: Session, account_seeds: list[dict]) -> None:
    for seed in account_seeds:
        exists = (
            db.query(Account)
            .filter(
                Account.holder_name.ilike(seed["holder_name"]),
                Account.account_type == seed["account_type"],
                Account.bank_name == seed["bank_name"],
            )
            .first()
        )
        if not exists:
            db.add(Account(**seed))
            print(
                "  Created account: "
                f"{seed['holder_name']} / {seed['bank_name']} / {seed['account_type']}"
            )
    db.commit()


def resolve_account_id(db: Session, source_type: str, holder_name: str) -> int:
    type_map = {
        "hdfc_cc": ("credit_card", "HDFC"),
        "hdfc_bank": ("savings", "HDFC"),
        "sbi_bank": ("savings", "SBI"),
        "kotak_bank": ("savings", "Kotak"),
    }
    account_type, bank_name = type_map[source_type]
    candidates = (
        db.query(Account)
        .filter(Account.account_type == account_type, Account.bank_name == bank_name)
        .all()
    )
    normalized_holder = " ".join(holder_name.split()).strip().lower()
    account = next(
        (
            candidate
            for candidate in candidates
            if candidate.holder_name.lower() == normalized_holder
            or candidate.holder_name.lower() in normalized_holder
            or normalized_holder in candidate.holder_name.lower()
        ),
        None,
    )
    if account is None:
        raise ValueError(f"No account found for {holder_name} / {bank_name} / {account_type}")
    return account.id


def _rule_based_categorize(
    description: str, db: Session, counterparty: str | None = None
) -> int | None:
    """Match against category rules only — no LLM calls."""
    haystacks = [text.lower() for text in (counterparty, description) if text]
    rules = db.query(CategoryRule).all()
    for rule in rules:
        keyword = rule.keyword.lower()
        if any(keyword in haystack for haystack in haystacks):
            return rule.category_id
    return None


def match_file(filename: str, file_rules: list[dict]) -> dict | None:
    for rule in file_rules:
        if filename.startswith(rule["prefix"]):
            return rule
    return None


def ingest_file(db: Session, pdf_path: Path, rule: dict) -> tuple[str, int]:
    """Ingest a single PDF. Returns (status, transaction_count)."""
    parser = registry.get(rule["source_type"])
    file_hash = parser.compute_hash(pdf_path)

    if db.query(Upload).filter(Upload.file_hash == file_hash).first():
        return "skipped (duplicate)", 0

    result = parser.parse(
        str(pdf_path),
        password=rule.get("password"),
        holder_name=rule.get("holder_name"),
        holders=rule.get("holders"),
        account_identifier=rule.get("account_identifier"),
    )

    all_txns = [txn for section_txns in result.sections.values() for txn in section_txns]
    if not all_txns:
        return "skipped (no transactions)", 0

    upload = Upload(
        filename=pdf_path.name,
        file_hash=result.file_hash,
        source_type=rule["source_type"],
        statement_month=result.statement_month,
        transaction_count=len(all_txns),
    )
    db.add(upload)
    db.flush()

    for txn in all_txns:
        account_id = resolve_account_id(db, rule["source_type"], txn.card_holder)
        category_id = _rule_based_categorize(txn.description, db, txn.counterparty)

        db.add(
            Transaction(
                date=txn.date,
                description=txn.description,
                amount=txn.amount,
                is_credit=txn.is_credit,
                transaction_type=txn.transaction_type,
                payment_method=txn.payment_method,
                account_id=account_id,
                category_id=category_id,
                section=txn.section,
                counterparty=txn.counterparty,
                reference_number=txn.reference_number,
                balance_after=txn.balance_after,
                upload_id=upload.id,
            )
        )

    db.commit()
    return "ingested", len(all_txns)


def main(directory: str, config_path: str | Path = DEFAULT_CONFIG_PATH) -> None:
    config = load_config(config_path)
    file_rules = config.get("file_rules", [])
    account_seeds = config.get("accounts", [])

    dir_path = Path(directory).resolve()
    if not dir_path.is_dir():
        print(f"Error: {dir_path} is not a directory")
        sys.exit(1)

    pdf_files = sorted(dir_path.glob("*.pdf")) + sorted(dir_path.glob("*.PDF"))
    if not pdf_files:
        print("No PDF files found.")
        return

    print(f"Found {len(pdf_files)} PDF files in {dir_path}\n")

    db = SessionLocal()
    try:
        print("Ensuring categories and accounts exist...")
        seed_default_categories(db)
        ensure_accounts(db, account_seeds)
        print()

        total_ingested = 0
        total_txns = 0
        total_skipped = 0
        total_errors = 0

        for pdf_path in pdf_files:
            rule = match_file(pdf_path.name, file_rules)
            if rule is None:
                print(f"  SKIP  {pdf_path.name} (unknown format)")
                total_skipped += 1
                continue

            try:
                status, count = ingest_file(db, pdf_path, rule)
                print(f"  {status.upper():30s} {pdf_path.name} ({count} txns)")
                if status == "ingested":
                    total_ingested += 1
                    total_txns += count
                else:
                    total_skipped += 1
            except Exception as exc:
                db.rollback()
                print(f"  ERROR {pdf_path.name}: {exc}")
                total_errors += 1

        print(f"\n{'=' * 60}")
        print(f"Files ingested : {total_ingested}")
        print(f"Files skipped  : {total_skipped}")
        print(f"Files errored  : {total_errors}")
        print(f"Total transactions: {total_txns}")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", nargs="?", default="statements")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    args = parser.parse_args()
    main(args.directory, args.config)
