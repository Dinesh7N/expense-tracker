import re
from datetime import date, datetime
from pathlib import Path

import pdfplumber

from app.services.parsers.base import BaseStatementParser, ParsedTransaction, ParseResult


class HdfcBankStatementParser(BaseStatementParser):
    source_type = "hdfc_bank"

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

    # Matches the first line of a transaction: date narration amounts
    _FIRST_LINE_RE = re.compile(
        r"^(\d{2}/\d{2}/\d{2,4})\s+(.+?)\s+(-?[\d,]+\.\d{2})\s+(-?[\d,]+\.\d{2})\s+([\d,]+\.\d{2})$"
    )

    def _extract_transactions(
        self, text: str, holder_name: str | None = None
    ) -> list[ParsedTransaction]:
        transactions: list[ParsedTransaction] = []
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        current_block: list[str] = []

        for line in lines:
            if re.match(r"^\d{2}/\d{2}/\d{2,4}\b", line):
                if current_block:
                    txn = self._parse_block(current_block, holder_name=holder_name)
                    if txn:
                        transactions.append(txn)
                current_block = [line]
            elif current_block:
                current_block.append(line)

        if current_block:
            txn = self._parse_block(current_block, holder_name=holder_name)
            if txn:
                transactions.append(txn)

        return transactions

    def _parse_block(
        self, lines: list[str], holder_name: str | None = None
    ) -> ParsedTransaction | None:
        # Extract date and amounts from the first line only
        match = self._FIRST_LINE_RE.match(lines[0])
        if not match:
            return None

        txn_date = self._parse_date(match.group(1))
        first_line_narration = match.group(2)
        withdrawal = self._parse_money(match.group(3))
        deposit = self._parse_money(match.group(4))
        balance = self._parse_money(match.group(5))

        # Full narration = first line narration + continuation lines
        narration = first_line_narration
        if len(lines) > 1:
            narration += " " + " ".join(lines[1:])

        amount = deposit if deposit is not None else withdrawal
        if txn_date is None or amount is None:
            return None

        is_credit = deposit is not None
        return ParsedTransaction(
            date=txn_date,
            description=narration,
            amount=amount,
            card_holder=holder_name or "Primary",
            section="bank",
            is_credit=is_credit,
            transaction_type=self._transaction_type(narration, is_credit),
            payment_method=self._payment_method(narration),
            counterparty=self._counterparty(narration),
            reference_number=self._reference_number(narration),
            balance_after=balance,
        )

    def _parse_date(self, raw: str) -> date | None:
        for fmt in ("%d/%m/%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                continue
        return None

    def _parse_money(self, raw: str) -> float | None:
        if raw in ("-", "0.00"):
            return None
        val = float(raw.replace(",", ""))
        return val if val != 0 else None

    def _payment_method(self, narration: str) -> str | None:
        upper = narration.upper()
        if upper.startswith("UPI"):
            return "upi"
        if upper.startswith("NEFT"):
            return "neft"
        if upper.startswith("ACH"):
            return "ach"
        return None

    def _transaction_type(self, narration: str, is_credit: bool) -> str:
        upper = narration.upper()
        if "CREDIT CARD PAYMENT" in upper:
            return "transfer"
        if is_credit:
            return "income"
        if "EMI" in upper or "BAJAJFIN" in upper:
            return "emi"
        return "spend"

    def _reference_number(self, narration: str) -> str | None:
        match = re.search(r"(?:REF|Ref)[:\s-]*([A-Za-z0-9]+)", narration)
        return match.group(1) if match else None

    def _counterparty(self, narration: str) -> str | None:
        if narration.upper().startswith("UPI-"):
            parts = narration.split("-")
            if len(parts) >= 2:
                return parts[1].strip() or None
        return None
