import re
from datetime import date, datetime
from pathlib import Path

import pdfplumber

from app.services.parsers.base import BaseStatementParser, ParsedTransaction, ParseResult


class SbiBankStatementParser(BaseStatementParser):
    source_type = "sbi_bank"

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
            text = "\n".join((page.extract_text() or "") for page in pdf.pages)

        result.transactions = self._extract_transactions(text, holder_name=holder_name)
        if result.transactions:
            result.statement_month = result.transactions[0].date.strftime("%Y-%m")
        result.sections = {"transactions": result.transactions}
        return result

    def _extract_transactions(
        self, text: str, holder_name: str | None = None
    ) -> list[ParsedTransaction]:
        transactions: list[ParsedTransaction] = []
        line_re = re.compile(
            r"^(\d{2}[/-]\d{2}[/-]\d{4})\s+(\d{2}[/-]\d{2}[/-]\d{4})\s+(.+?)\s+([A-Za-z0-9/-]+)\s+([\d,]+\.\d{2}|-)\s+([\d,]+\.\d{2}|-)\s+([\d,]+\.\d{2})$"
        )

        for raw_line in text.splitlines():
            line = raw_line.strip()
            match = line_re.match(line)
            if not match:
                continue

            txn_date = self._parse_date(match.group(1))
            description = match.group(3)
            reference_number = match.group(4)
            debit = self._parse_money(match.group(5))
            credit = self._parse_money(match.group(6))
            balance = self._parse_money(match.group(7))
            amount = credit if credit is not None else debit
            if txn_date is None or amount is None:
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
                    reference_number=reference_number,
                    balance_after=balance,
                )
            )

        return transactions

    def _parse_date(self, raw: str) -> date | None:
        for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                continue
        return None

    def _parse_money(self, raw: str) -> float | None:
        if raw == "-":
            return None
        return float(raw.replace(",", ""))

    def _payment_method(self, description: str) -> str | None:
        upper = description.upper()
        if "UPI" in upper:
            return "upi"
        if "NEFT" in upper:
            return "neft"
        return None

    def _counterparty(self, description: str) -> str | None:
        parts = description.split("/")
        if len(parts) >= 4 and "UPI" in description.upper():
            return parts[3].strip() or None
        return None
