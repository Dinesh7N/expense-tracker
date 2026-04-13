from datetime import date, datetime
from pathlib import Path

import pdfplumber

from app.services.parsers.base import BaseStatementParser, ParsedTransaction, ParseResult


class KotakBankStatementParser(BaseStatementParser):
    source_type = "kotak_bank"

    def parse(
        self,
        pdf_path: str | Path,
        password: str | None = None,
        holder_name: str | None = None,
        holders: list[dict[str, str]] | None = None,
        account_identifier: str | None = None,
    ) -> ParseResult:
        result = ParseResult(file_hash=self.compute_hash(pdf_path))
        open_kwargs: dict[str, str] = {}
        if password:
            open_kwargs["password"] = password

        with pdfplumber.open(pdf_path, **open_kwargs) as pdf:
            rows: list[list[str | None]] = []
            for page in pdf.pages:
                for table in page.extract_tables():
                    rows.extend(table)

        result.transactions = self._extract_transactions(rows, holder_name=holder_name)
        if result.transactions:
            result.statement_month = result.transactions[0].date.strftime("%Y-%m")
        result.sections = {"transactions": result.transactions}
        return result

    def _extract_transactions(
        self, rows: list[list[str | None]], holder_name: str | None = None
    ) -> list[ParsedTransaction]:
        transactions: list[ParsedTransaction] = []

        for row in rows:
            if len(row) < 7:
                continue
            serial, date_str, description, ref, withdrawal, deposit, balance = (
                (cell or "").strip() for cell in row[:7]
            )
            if not serial or not serial.isdigit():
                continue

            txn_date = self._parse_date(date_str)
            if txn_date is None:
                continue

            description = description.replace("\n", " ").strip()
            debit = self._parse_money(withdrawal)
            credit = self._parse_money(deposit)
            balance_val = self._parse_money(balance)
            amount = credit if credit is not None else debit
            if amount is None:
                continue

            is_credit = credit is not None
            transactions.append(
                ParsedTransaction(
                    date=txn_date,
                    description=description,
                    amount=amount,
                    card_holder=holder_name or "Primary",
                    section="bank",
                    is_credit=is_credit,
                    transaction_type="income" if is_credit else "spend",
                    payment_method=self._payment_method(description),
                    counterparty=self._counterparty(description),
                    reference_number=ref or None,
                    balance_after=balance_val,
                )
            )

        return transactions

    def _parse_date(self, raw: str) -> date | None:
        for fmt in ("%d %b %Y", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(raw.strip(), fmt).date()
            except ValueError:
                continue
        return None

    def _parse_money(self, raw: str) -> float | None:
        if not raw or raw in ("-", ""):
            return None
        cleaned = raw.strip().replace(",", "")
        if not cleaned:
            return None
        return float(cleaned)

    def _payment_method(self, description: str) -> str | None:
        upper = description.upper()
        if upper.startswith("UPI/"):
            return "upi"
        if upper.startswith("NEFT"):
            return "neft"
        return None

    def _counterparty(self, description: str) -> str | None:
        if description.upper().startswith("UPI/"):
            parts = description.split("/")
            if len(parts) >= 2:
                return parts[1].strip() or None
        return None
