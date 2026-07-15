from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base
from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction
from app.models.transfer_link import TransferLink
from app.models.upload import Upload
from app.services import analytics


def _sqlite_to_char(value, fmt):
    if value is None or fmt != "YYYY-MM":
        return value
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m")
    return str(value)[:7]


def make_session() -> Session:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def register_functions(connection, _record):
        connection.create_function("to_char", 2, _sqlite_to_char)

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    return session_factory()


def seed_ledger(session: Session) -> None:
    primary = Account(holder_name="Alice", account_type="credit_card", bank_name="HDFC", label="CC")
    secondary = Account(
        holder_name="Bob", account_type="credit_card", bank_name="HDFC", label="Addon"
    )
    groceries = Category(name="Groceries")
    investments = Category(name="Investments/SIP", exclude_from_analytics=True)
    session.add_all([primary, secondary, groceries, investments])
    session.flush()

    upload = Upload(
        filename="sample.pdf", file_hash="hash", source_type="hdfc_cc", transaction_count=5
    )
    session.add(upload)
    session.flush()

    grocery_txn = Transaction(
        date=date(2026, 3, 3),
        description="BigBasket",
        amount=Decimal("500.00"),
        account_id=primary.id,
        category_id=groceries.id,
        upload_id=upload.id,
        section="domestic",
        counterparty="BigBasket",
    )
    uncategorized_txn = Transaction(
        date=date(2026, 3, 4),
        description="Unknown Merchant",
        amount=Decimal("250.00"),
        account_id=primary.id,
        upload_id=upload.id,
        section="domestic",
    )
    excluded_txn = Transaction(
        date=date(2026, 3, 4),
        description="Monthly SIP",
        amount=Decimal("2000.00"),
        account_id=primary.id,
        category_id=investments.id,
        upload_id=upload.id,
        section="domestic",
        counterparty="Zerodha",
    )
    transfer_debit = Transaction(
        date=date(2026, 3, 5),
        description="Credit Card Payment",
        amount=Decimal("1000.00"),
        account_id=primary.id,
        upload_id=upload.id,
        section="domestic",
        transaction_type="transfer",
    )
    other_holder = Transaction(
        date=date(2026, 4, 1),
        description="Netflix",
        amount=Decimal("300.00"),
        account_id=secondary.id,
        upload_id=upload.id,
        section="international",
        counterparty="Netflix",
    )
    session.add_all([grocery_txn, uncategorized_txn, excluded_txn, transfer_debit, other_holder])
    session.flush()
    session.add(
        TransferLink(
            transaction_id_1=transfer_debit.id,
            transaction_id_2=other_holder.id,
            link_type="cc_payment",
        )
    )
    session.commit()


def test_spending_by_category_excludes_transfer_links_and_keeps_uncategorized() -> None:
    session = make_session()
    seed_ledger(session)

    rows = analytics.spending_by_category(session)

    assert [row["category_name"] for row in rows] == ["Groceries", "Uncategorized"]
    assert rows[0]["total"] == 500.0
    assert rows[1]["total"] == 250.0


def test_summary_and_monthly_trend_respect_holder_filters() -> None:
    session = make_session()
    seed_ledger(session)

    summary = analytics.summary(session, holder="alice")
    trend = analytics.monthly_trend(session, holder="alice", months=12)

    assert summary["total_spend"] == 750.0
    assert summary["top_category"] == "Groceries"
    assert trend == [{"month": "2026-03", "total": 750.0, "by_holder": {"Alice": 750.0}}]


def test_top_merchants_uses_counterparty_and_ignores_linked_transfers() -> None:
    session = make_session()
    seed_ledger(session)

    rows = analytics.top_merchants(session, holder="all", limit=5)

    assert rows[0]["description"] == "BigBasket"
    assert all(row["description"] != "Credit Card Payment" for row in rows)
    assert all(row["description"] != "Zerodha" for row in rows)


def test_card_comparison_excludes_analytics_categories() -> None:
    session = make_session()
    seed_ledger(session)

    comparison = analytics.card_comparison(session)

    assert comparison["by_holder"] == [
        {"holder_name": "Alice", "total": 750.0, "domestic": 750.0}
    ]
