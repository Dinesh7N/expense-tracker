import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


@dataclass
class ParsedTransaction:
    date: date
    description: str
    amount: float
    card_holder: str
    section: str
    is_credit: bool = False
    transaction_type: str = "spend"
    payment_method: str | None = None
    counterparty: str | None = None
    reference_number: str | None = None
    balance_after: float | None = None


@dataclass
class ParseResult:
    transactions: list[ParsedTransaction] = field(default_factory=list)
    file_hash: str = ""
    statement_month: str | None = None
    sections: dict[str, list[ParsedTransaction]] = field(default_factory=dict)


class BaseStatementParser(ABC):
    source_type: str

    def compute_hash(self, pdf_path: str | Path) -> str:
        digest = hashlib.sha256()
        with open(pdf_path, "rb") as handle:
            for chunk in iter(lambda: handle.read(8192), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @abstractmethod
    def parse(
        self,
        pdf_path: str | Path,
        password: str | None = None,
        holder_name: str | None = None,
        holders: list[dict[str, str]] | None = None,
        account_identifier: str | None = None,
    ) -> ParseResult:
        raise NotImplementedError
