from collections.abc import Generator
from datetime import date
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.datastructures import UploadFile

from app.database import Base, get_db
from app.main import app
from app.models.account import Account
from app.models.category import Category, CategoryRule
from app.models.transaction import Transaction
from app.models.upload import Upload
from app.services.parsers.base import ParsedTransaction, ParseResult


def _sqlite_to_char(value, fmt):
    if value is None or fmt != "YYYY-MM":
        return value
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m")
    return str(value)[:7]


engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(engine, "connect")
def register_functions(connection, _record):
    connection.create_function("to_char", 2, _sqlite_to_char)


TestingSessionLocal = sessionmaker(bind=engine)
Base.metadata.create_all(bind=engine)


def override_get_db() -> Generator[Session]:
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def reset_db() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    session.add_all(
        [
            Account(holder_name="Alice", account_type="credit_card", bank_name="HDFC", label="CC"),
            Account(holder_name="Bob", account_type="credit_card", bank_name="HDFC", label="Addon"),
            Category(name="Groceries"),
            Category(name="Subscriptions"),
        ]
    )
    session.flush()
    groceries = session.query(Category).filter(Category.name == "Groceries").one()
    session.add(CategoryRule(keyword="bigbasket", category_id=groceries.id))
    session.commit()
    session.close()


def fake_parse_result() -> ParseResult:
    transactions = [
        ParsedTransaction(
            date=date(2026, 3, 10),
            description="BigBasket Order",
            amount=1250.0,
            card_holder="Alice",
            section="domestic",
            counterparty="BigBasket",
        ),
        ParsedTransaction(
            date=date(2026, 3, 11),
            description="Unknown Merchant",
            amount=400.0,
            card_holder="Bob",
            section="domestic",
        ),
    ]
    return ParseResult(
        transactions=transactions,
        file_hash="preview-hash",
        statement_month="2026-03",
        sections={"alice_domestic": [transactions[0]], "bob_domestic": [transactions[1]]},
    )


def test_parse_pdf_deletes_preview_temp_file(monkeypatch) -> None:
    from app.routers import uploads

    parsed_paths: list[Path] = []

    class FakeParser:
        def parse(self, path, **_kwargs):
            parsed_path = Path(path)
            assert parsed_path.exists()
            parsed_paths.append(parsed_path)
            return ParseResult(transactions=[], file_hash="temp-cleanup", sections={})

    monkeypatch.setattr(uploads.registry, "get", lambda _source_type: FakeParser())

    result = uploads._parse_pdf(
        UploadFile(file=BytesIO(b"%PDF-1.4 fake"), filename="statement.pdf"),
        "hdfc_cc",
        password=None,
    )

    assert result.file_hash == "temp-cleanup"
    assert parsed_paths
    assert not parsed_paths[0].exists()


def test_parse_pdf_persists_ingested_file(monkeypatch, tmp_path) -> None:
    from app.routers import uploads

    class FakeParser:
        def parse(self, path, **_kwargs):
            assert Path(path).exists()
            return ParseResult(transactions=[], file_hash="persisted-hash", sections={})

    monkeypatch.setattr(uploads.registry, "get", lambda _source_type: FakeParser())
    monkeypatch.setattr(uploads, "UPLOAD_DIR", tmp_path)

    result = uploads._parse_pdf(
        UploadFile(file=BytesIO(b"%PDF-1.4 fake"), filename="statement.pdf"),
        "hdfc_cc",
        password=None,
        persist_file=True,
    )

    assert result.file_hash == "persisted-hash"
    assert (tmp_path / "persisted-hash.pdf").exists()


def test_health_endpoint() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_upload_preview_confirm_and_list_flow(monkeypatch) -> None:
    reset_db()
    monkeypatch.setattr(
        "app.routers.uploads._parse_pdf", lambda *_args, **_kwargs: fake_parse_result()
    )

    preview_response = client.post(
        "/api/uploads/preview",
        files={"file": ("statement.pdf", b"%PDF-1.4 fake", "application/pdf")},
        data={"source_type": "hdfc_cc"},
    )

    assert preview_response.status_code == 200
    preview_json = preview_response.json()
    assert preview_json["total_transactions"] == 2
    assert preview_json["sections"]["alice_domestic"][0]["suggested_category_name"] == "Groceries"

    confirm_response = client.post(
        "/api/uploads/confirm",
        json={
            "filename": preview_json["filename"],
            "file_hash": preview_json["file_hash"],
            "source_type": preview_json["source_type"],
            "statement_month": preview_json["statement_month"],
            "transactions": [
                item for transactions in preview_json["sections"].values() for item in transactions
            ],
        },
    )
    assert confirm_response.status_code == 200

    list_response = client.get("/api/uploads")
    assert list_response.status_code == 200
    uploads = list_response.json()
    assert len(uploads) == 1
    assert uploads[0]["transaction_count"] == 2


def test_transactions_and_dashboard_endpoints(monkeypatch) -> None:
    reset_db()
    monkeypatch.setattr(
        "app.routers.uploads._parse_pdf", lambda *_args, **_kwargs: fake_parse_result()
    )
    preview = client.post(
        "/api/uploads/preview",
        files={"file": ("statement.pdf", b"%PDF-1.4 fake", "application/pdf")},
        data={"source_type": "hdfc_cc"},
    ).json()
    client.post(
        "/api/uploads/confirm",
        json={
            "filename": preview["filename"],
            "file_hash": preview["file_hash"],
            "source_type": preview["source_type"],
            "statement_month": preview["statement_month"],
            "transactions": [item for values in preview["sections"].values() for item in values],
        },
    )

    transactions_response = client.get(
        "/api/transactions",
        params={"holder": "alice", "account_type": "credit_card"},
    )
    assert transactions_response.status_code == 200
    transactions = transactions_response.json()
    assert len(transactions) == 1

    update_response = client.patch(
        f"/api/transactions/{transactions[0]['id']}", json={"category_id": None}
    )
    assert update_response.status_code == 200
    assert update_response.json()["category_id"] is None

    summary_response = client.get("/api/dashboard/summary", params={"card": "all"})
    assert summary_response.status_code == 200
    assert summary_response.json()["transaction_count"] == 2

    spending_response = client.get("/api/dashboard/spending-by-category", params={"card": "all"})
    assert spending_response.status_code == 200
    assert len(spending_response.json()) >= 1


def test_bulk_update_rejects_unknown_category() -> None:
    reset_db()
    session = TestingSessionLocal()
    account = session.query(Account).filter(Account.holder_name == "Alice").one()
    upload = Upload(
        filename="seed.pdf", file_hash="bulk-hash", source_type="hdfc_cc", transaction_count=1
    )
    session.add(upload)
    session.flush()
    transaction = Transaction(
        date=date(2026, 3, 10),
        description="Bulk Update Candidate",
        amount=100,
        account_id=account.id,
        upload_id=upload.id,
    )
    session.add(transaction)
    session.commit()
    session.refresh(transaction)
    session.close()

    response = client.patch(
        "/api/transactions/bulk",
        json={"transaction_ids": [transaction.id], "category_id": 99999},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Category not found"


def test_category_exclude_from_analytics_flag_round_trip() -> None:
    reset_db()

    create_response = client.post(
        "/api/categories",
        json={"name": "Investments/SIP", "exclude_from_analytics": True},
    )

    assert create_response.status_code == 201
    created = create_response.json()
    assert created["exclude_from_analytics"] is True

    update_response = client.put(
        f"/api/categories/{created['id']}",
        json={
            "name": "Investments/SIP",
            "icon": None,
            "parent_id": None,
            "exclude_from_analytics": False,
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["exclude_from_analytics"] is False


def test_transaction_delete_and_rename() -> None:
    reset_db()
    session = TestingSessionLocal()
    account = session.query(Account).filter(Account.holder_name == "Alice").one()
    upload = Upload(
        filename="seed.pdf", file_hash="seed-hash", source_type="hdfc_cc", transaction_count=2
    )
    session.add(upload)
    session.flush()
    transaction_1 = Transaction(
        date=date(2026, 3, 10),
        description="Original Description",
        amount=100,
        account_id=account.id,
        upload_id=upload.id,
    )
    transaction_2 = Transaction(
        date=date(2026, 3, 11),
        description="Delete Me",
        amount=200,
        account_id=account.id,
        upload_id=upload.id,
    )
    session.add_all([transaction_1, transaction_2])
    session.commit()
    session.refresh(transaction_1)
    session.refresh(transaction_2)
    session.close()

    rename_response = client.patch(
        f"/api/transactions/{transaction_1.id}", json={"description": "Renamed Transaction"}
    )
    assert rename_response.status_code == 200
    assert rename_response.json()["description"] == "Renamed Transaction"

    delete_response = client.delete(f"/api/transactions/{transaction_2.id}")
    assert delete_response.status_code == 204

    session = TestingSessionLocal()
    deleted = session.get(Transaction, transaction_2.id)
    assert deleted is not None
    assert deleted.is_active is False
    session.close()

    list_response = client.get("/api/transactions")
    descriptions = [item["description"] for item in list_response.json()]
    assert "Renamed Transaction" in descriptions
    assert "Delete Me" not in descriptions


def test_transfer_detection_linking_and_unlinking() -> None:
    reset_db()
    session = TestingSessionLocal()
    primary = session.query(Account).filter(Account.holder_name == "Alice").one()
    secondary = session.query(Account).filter(Account.holder_name == "Bob").one()
    primary.account_type = "savings"
    primary.account_identifier = "1111"
    secondary.account_type = "savings"
    secondary.account_identifier = "2222"
    upload = Upload(
        filename="transfer.pdf",
        file_hash="transfer-hash",
        source_type="hdfc_bank",
        transaction_count=2,
    )
    session.add(upload)
    session.flush()
    debit = Transaction(
        date=date(2026, 3, 15),
        description="Transfer to account 2222",
        amount=750,
        account_id=primary.id,
        upload_id=upload.id,
        is_credit=False,
        transaction_type="spend",
    )
    credit = Transaction(
        date=date(2026, 3, 16),
        description="Incoming from 1111",
        amount=750,
        account_id=secondary.id,
        upload_id=upload.id,
        is_credit=True,
        transaction_type="income",
    )
    session.add_all([debit, credit])
    session.commit()
    session.refresh(debit)
    session.refresh(credit)
    session.close()

    detect_response = client.post("/api/transfers/detect", json={})
    assert detect_response.status_code == 200
    detect_json = detect_response.json()
    assert len(detect_json["candidates"]) == 1
    assert detect_json["candidates"][0]["debit_transaction"]["id"] == debit.id
    assert detect_json["candidates"][0]["credit_transaction"]["id"] == credit.id
    assert detect_json["candidates"][0]["matched_account_identifier"] == "2222"

    link_response = client.post(
        "/api/transfers/link",
        json={"transaction_id_1": debit.id, "transaction_id_2": credit.id},
    )
    assert link_response.status_code == 201
    assert link_response.json()["link_type"] == "self_transfer"

    links_response = client.get("/api/transfers/links")
    assert links_response.status_code == 200
    links = links_response.json()
    assert len(links) == 1
    assert {links[0]["transaction_1"]["id"], links[0]["transaction_2"]["id"]} == {
        debit.id,
        credit.id,
    }

    unlink_response = client.delete(f"/api/transfers/links/{links[0]['id']}")
    assert unlink_response.status_code == 204

    second_detect_response = client.post("/api/transfers/detect", json={})
    assert second_detect_response.status_code == 200
    assert len(second_detect_response.json()["candidates"]) == 1
