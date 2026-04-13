from datetime import date, datetime

from pydantic import BaseModel


class ParsedTransaction(BaseModel):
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
    suggested_category_id: int | None = None
    suggested_category_name: str | None = None


class UploadPreviewResponse(BaseModel):
    filename: str
    file_hash: str
    source_type: str
    statement_month: str | None = None
    sections: dict[str, list[ParsedTransaction]]
    total_transactions: int
    duplicate: bool


class UploadConfirmRequest(BaseModel):
    filename: str
    file_hash: str
    source_type: str
    account_id: int | None = None
    statement_month: str | None = None
    statement_from: date | None = None
    statement_to: date | None = None
    transactions: list[ParsedTransaction]


class UploadOut(BaseModel):
    id: int
    filename: str
    file_hash: str
    source_type: str
    account_id: int | None = None
    statement_month: str | None
    statement_from: date | None = None
    statement_to: date | None = None
    transaction_count: int | None
    uploaded_at: datetime | None = None
    model_config = {"from_attributes": True}


class IngestResponse(BaseModel):
    upload_id: int
    transaction_count: int
    statement_month: str | None = None
    uncategorized_count: int
    status: str
