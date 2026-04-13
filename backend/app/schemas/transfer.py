from datetime import datetime

from pydantic import BaseModel

from app.schemas.transaction import TransactionOut


class TransferDetectRequest(BaseModel):
    date_from: str | None = None
    date_to: str | None = None


class TransferCandidate(BaseModel):
    debit_transaction: TransactionOut
    credit_transaction: TransactionOut
    matched_account_identifier: str


class TransferDetectResponse(BaseModel):
    candidates: list[TransferCandidate]


class TransferLinkCreate(BaseModel):
    transaction_id_1: int
    transaction_id_2: int
    link_type: str = "self_transfer"


class TransferLinkOut(BaseModel):
    id: int
    transaction_1: TransactionOut
    transaction_2: TransactionOut
    link_type: str
    created_at: datetime | None = None

    model_config = {"from_attributes": True}
