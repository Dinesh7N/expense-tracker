"""HDFC credit card statement parser.

Handles two PDF formats:
- New format (Sep 2025+): DD/MM/YYYY| HH:MM Description C Amount l
- Old format (pre-Sep 2025): DD/MM/YYYY HH:MM:SS Description [Rewards] Amount[Cr]
"""

import re
from datetime import date
from pathlib import Path

import pdfplumber

from app.services.parsers.base import BaseStatementParser, ParsedTransaction, ParseResult

NOISE_PATTERNS = [
    r"IGST-VPS",
    r"PETRO SURCHARGE WAIVER",
    r"CONSOLIDATED FCY MARKUP",
    r"CREDIT CARD PAYMENT",
    r"1% on all DCC Transaction",
]

# New format: DD/MM/YYYY| HH:MM Description C Amount l
TXN_NEW_RE = re.compile(
    r"^(\d{2}/\d{2}/\d{4})\s*\|\s*\d{2}:\d{2}\s+(.+?)\s+C\s+([\d,]+\.\d{2})\s*l$"
)

# Old format: DD/MM/YYYY HH:MM:SS Description Amount[Cr]
TXN_OLD_RE = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+\d{2}:\d{2}:\d{2}\s+(.+?)\s+([\d,]+\.\d{2})(Cr)?$")

# Old format without time (e.g. refund lines): DD/MM/YYYY Description Amount[Cr]
TXN_OLD_NOTIME_RE = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+(.+?)\s+([\d,]+\.\d{2})(Cr)?$")

SECTION_INTL_RE = re.compile(r"^International Transactions")
SECTION_DOMESTIC_RE = re.compile(r"^Domestic Transactions")
UPPER_HOLDER_RE = re.compile(r"^[A-Z][A-Z\s.&'-]{2,}$")


class HdfcCcStatementParser(BaseStatementParser):
    source_type = "hdfc_cc"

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
            all_text = ""
            for page in pdf.pages:
                all_text += (page.extract_text() or "") + "\n"

        result.transactions = self._extract_transactions(all_text, holders=holders)
        result.statement_month = self._detect_statement_month(all_text)
        sections: dict[str, list[ParsedTransaction]] = {}
        for transaction in result.transactions:
            if transaction.section == "international":
                section_name = "international"
            else:
                holder_key = re.sub(r"[^a-z0-9]+", "_", transaction.card_holder.lower()).strip("_")
                section_name = f"{holder_key or 'primary'}_{transaction.section}"
            sections.setdefault(section_name, []).append(transaction)
        result.sections = sections
        return result

    def _extract_transactions(
        self, full_text: str, holders: list[dict[str, str]] | None = None
    ) -> list[ParsedTransaction]:
        transactions: list[ParsedTransaction] = []
        current_holder: str | None = None
        current_section = "domestic"
        holder_patterns = self._holder_patterns(holders)
        previous_meaningful_line: str | None = None

        for line in full_text.split("\n"):
            line = line.strip()
            if not line:
                continue
            if SECTION_INTL_RE.search(line):
                current_section = "international"
                previous_meaningful_line = line
                continue
            if SECTION_DOMESTIC_RE.search(line):
                current_holder = (
                    self._match_holder(previous_meaningful_line, holder_patterns) or current_holder
                )
                current_holder = (
                    current_holder or self._normalize_holder(previous_meaningful_line) or "Primary"
                )
                current_section = "domestic"
                previous_meaningful_line = line
                continue
            matched_holder = self._match_holder(line, holder_patterns)
            if matched_holder:
                current_holder = matched_holder
                previous_meaningful_line = line
                continue
            if any(re.search(pattern, line) for pattern in NOISE_PATTERNS):
                continue

            txn = self._parse_line(line, current_holder or "Primary", current_section)
            if txn is not None:
                transactions.append(txn)
            previous_meaningful_line = line

        return transactions

    def _holder_patterns(
        self, holders: list[dict[str, str]] | None
    ) -> list[tuple[re.Pattern[str], str]]:
        patterns: list[tuple[re.Pattern[str], str]] = []
        for holder in holders or []:
            pattern = holder.get("pattern")
            name = holder.get("name")
            if not pattern or not name:
                continue
            patterns.append(
                (re.compile(rf"^{re.escape(pattern.strip())}\b", re.IGNORECASE), name.strip())
            )
        return patterns

    def _match_holder(
        self, line: str | None, holder_patterns: list[tuple[re.Pattern[str], str]]
    ) -> str | None:
        if not line:
            return None
        for pattern, name in holder_patterns:
            if pattern.search(line):
                return name
        return self._normalize_holder(line)

    def _normalize_holder(self, line: str | None) -> str | None:
        if not line or not UPPER_HOLDER_RE.match(line):
            return None
        if "TRANSACTIONS" in line or "STATEMENT" in line or line.isdigit():
            return None
        return " ".join(part.capitalize() for part in line.split())

    def _parse_line(self, line: str, holder: str, section: str) -> ParsedTransaction | None:
        # Try new format first
        match = TXN_NEW_RE.match(line)
        if match:
            date_str, middle, amount_str = match.groups()
            is_credit = middle.rstrip().endswith("+")
            description = self._clean_description(middle)
            return self._build_txn(date_str, description, amount_str, holder, section, is_credit)

        # Try old format with time
        match = TXN_OLD_RE.match(line)
        if not match:
            # Try old format without time
            match = TXN_OLD_NOTIME_RE.match(line)
        if match:
            date_str, middle, amount_str, cr_marker = match.groups()
            is_credit = cr_marker is not None
            description = self._clean_description_old(middle)
            if not description:
                return None
            return self._build_txn(date_str, description, amount_str, holder, section, is_credit)

        return None

    def _build_txn(
        self,
        date_str: str,
        description: str,
        amount_str: str,
        holder: str,
        section: str,
        is_credit: bool,
    ) -> ParsedTransaction | None:
        if not description:
            return None
        try:
            day, month, year = date_str.split("/")
            txn_date = date(int(year), int(month), int(day))
            amount = float(amount_str.replace(",", ""))
        except ValueError:
            return None

        return ParsedTransaction(
            date=txn_date,
            description=description,
            amount=amount,
            card_holder=holder,
            section=section,
            is_credit=is_credit,
        )

    def _clean_description(self, raw: str) -> str:
        desc = raw.strip()
        desc = re.sub(r"\s*\+\s*$", "", desc)
        desc = re.sub(r"\s*[+\-]\s+\d+\s*$", "", desc)
        desc = re.sub(r"\s+[A-Z]{3}\s+[\d,]+\.\d{2}", "", desc)
        desc = re.sub(r"\(Ref#[^)]*\)", "", desc)
        return re.sub(r"\s+", " ", desc).strip()

    def _clean_description_old(self, raw: str) -> str:
        desc = raw.strip()
        # Remove trailing reward points (e.g. "30", "80", "- 20")
        desc = re.sub(r"\s+[-+]?\s*\d+\s*$", "", desc)
        # Remove currency amounts for international (e.g. "USD 99.00")
        desc = re.sub(r"\s+[A-Z]{3}\s+[\d,]+\.\d{2}", "", desc)
        desc = re.sub(r"\(Ref#[^)]*\)", "", desc)
        return re.sub(r"\s+", " ", desc).strip()

    def _detect_statement_month(self, text: str) -> str | None:
        for pattern in (
            r"Statement Date[:\s]+\d{1,2}[/\s]+(\w+)[,/]?\s*(\d{4})",
            r"Statement Date\s*:\s*(\d{2})/(\d{2})/(\d{4})",
            r"Billing Period.*?-\s*\d{1,2}\s+(\w+),?\s+(\d{4})",
        ):
            match = re.search(pattern, text)
            if not match:
                continue
            groups = match.groups()
            if len(groups) == 3 and groups[0].isdigit():
                # DD/MM/YYYY format
                return f"{groups[2]}-{groups[1]}"
            month_str, year = groups[0], groups[1]
            month = {
                "jan": "01",
                "feb": "02",
                "mar": "03",
                "apr": "04",
                "may": "05",
                "jun": "06",
                "jul": "07",
                "aug": "08",
                "sep": "09",
                "oct": "10",
                "nov": "11",
                "dec": "12",
            }.get(month_str[:3].lower())
            if month:
                return f"{year}-{month}"
        return None
