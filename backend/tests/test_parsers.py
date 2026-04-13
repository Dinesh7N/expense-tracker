from pathlib import Path

from app.services.parser_registry import registry
from app.services.parsers.hdfc_bank import HdfcBankStatementParser
from app.services.parsers.hdfc_cc import HdfcCcStatementParser
from app.services.parsers.kotak_bank import KotakBankStatementParser
from app.services.parsers.sbi_bank import SbiBankStatementParser


def test_registry_contains_supported_source_types() -> None:
    assert registry.get("hdfc_cc").source_type == "hdfc_cc"
    assert registry.get("hdfc_bank").source_type == "hdfc_bank"
    assert registry.get("sbi_bank").source_type == "sbi_bank"
    assert registry.get("kotak_bank").source_type == "kotak_bank"


def test_compute_hash_is_stable_for_same_file_content(tmp_path: Path) -> None:
    pdf_path = tmp_path / "statement.pdf"
    pdf_path.write_bytes(b"same content")

    parser = HdfcCcStatementParser()
    assert parser.compute_hash(pdf_path) == parser.compute_hash(pdf_path)


def test_hdfc_cc_extracts_statement_month_and_credit_marker() -> None:
    parser = HdfcCcStatementParser()

    assert parser._detect_statement_month("Statement Date 30 Mar, 2026") == "2026-03"

    txn = parser._parse_line(
        "15/03/2026 | 12:30 JOCKEYSANGAREDDY + C 399.00 l",
        "Primary",
        "domestic",
    )

    assert txn is not None
    assert txn.is_credit is True
    assert txn.description == "JOCKEYSANGAREDDY"
    assert txn.amount == 399.0


def test_hdfc_bank_parses_multiline_block() -> None:
    parser = HdfcBankStatementParser()
    txn = parser._parse_block(
        [
            (
                "01/03/2026 UPI-JOHN DOE-johndoe@upi-YESB0YBLUPI-117998251776 "
                "1,200.00 0.00 10,000.00"
            ),
            "Naturals Salon",
        ]
    )

    assert txn is not None
    assert txn.payment_method == "upi"
    assert txn.counterparty == "JOHN DOE"
    assert txn.is_credit is False
    assert txn.balance_after == 10000.0


def test_sbi_bank_parses_table_line() -> None:
    parser = SbiBankStatementParser()
    transactions = parser._extract_transactions(
        "01/03/2026 01/03/2026 BY TRANSFER-UPI/CR/123456/LICIOUS/HDFC/9999999999 "
        "123456 500.00 - 1000.00"
    )

    assert len(transactions) == 1
    assert transactions[0].payment_method == "upi"
    assert transactions[0].reference_number == "123456"


def test_kotak_bank_parses_table_line() -> None:
    parser = KotakBankStatementParser()
    transactions = parser._extract_transactions(
        [
            [
                "1",
                "01/03/2026",
                "UPI/Licious/643525549032/UPI Collect",
                "UPI-643525549032",
                "350.00",
                "-",
                "4000.00",
            ]
        ]
    )

    assert len(transactions) == 1
    assert transactions[0].counterparty == "Licious"
    assert transactions[0].payment_method == "upi"
