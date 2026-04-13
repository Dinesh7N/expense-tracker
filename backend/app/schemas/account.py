from datetime import datetime

from pydantic import BaseModel


class AccountBase(BaseModel):
    holder_name: str
    account_type: str
    bank_name: str
    account_identifier: str | None = None
    label: str | None = None


class AccountCreate(AccountBase):
    pass


class AccountUpdate(AccountBase):
    pass


class AccountOut(AccountBase):
    id: int
    created_at: datetime | None = None

    model_config = {"from_attributes": True}
