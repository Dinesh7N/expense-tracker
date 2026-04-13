from datetime import date

from pydantic import BaseModel


class TransactionOut(BaseModel):
    id: int
    date: date
    description: str
    amount: float
    is_credit: bool
    transaction_type: str
    payment_method: str | None = None
    account_id: int
    account_holder: str | None = None
    account_type: str | None = None
    bank_name: str | None = None
    category_id: int | None = None
    category_name: str | None = None
    section: str | None = None
    counterparty: str | None = None
    reference_number: str | None = None
    balance_after: float | None = None
    upload_id: int
    model_config = {"from_attributes": True}


class TransactionUpdate(BaseModel):
    category_id: int | None = None
    description: str | None = None


class BulkCategoryUpdate(BaseModel):
    transaction_ids: list[int]
    category_id: int | None


class TagAndLearnRequest(BaseModel):
    category_id: int
    keyword: str | None = None  # Optional custom keyword; defaults to counterparty or description


class TagAndLearnResponse(BaseModel):
    transaction_id: int
    category_id: int
    rule_keyword: str
    matched_count: int  # how many other transactions were also updated
