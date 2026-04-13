from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.upload import Upload
from app.schemas.account import AccountCreate, AccountOut, AccountUpdate

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def _normalize(value: str) -> str:
    return " ".join(value.split()).strip().lower()


def _existing_account(
    db: Session, payload: AccountCreate | AccountUpdate, account_id: int | None = None
):
    query = (
        db.query(Account)
        .filter(func.lower(Account.holder_name) == _normalize(payload.holder_name))
        .filter(func.lower(Account.account_type) == payload.account_type.lower())
        .filter(func.lower(Account.bank_name) == payload.bank_name.lower())
        .filter(
            func.coalesce(func.lower(Account.account_identifier), "")
            == (payload.account_identifier or "").lower()
        )
        .filter(func.coalesce(func.lower(Account.label), "") == (payload.label or "").lower())
    )
    if account_id is not None:
        query = query.filter(Account.id != account_id)
    return query.first()


@router.get("", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return (
        db.query(Account)
        .order_by(Account.holder_name, Account.bank_name, Account.account_type)
        .all()
    )


@router.get("/holders", response_model=list[str])
def list_holders(db: Session = Depends(get_db)):
    rows = db.query(Account.holder_name).distinct().order_by(Account.holder_name).all()
    return [row[0] for row in rows]


@router.post("", response_model=AccountOut, status_code=201)
def create_account(payload: AccountCreate, db: Session = Depends(get_db)):
    if _existing_account(db, payload):
        raise HTTPException(400, "Account already exists")
    account = Account(
        holder_name=payload.holder_name.strip(),
        account_type=payload.account_type.strip(),
        bank_name=payload.bank_name.strip(),
        account_identifier=payload.account_identifier.strip()
        if payload.account_identifier
        else None,
        label=payload.label.strip() if payload.label else None,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


@router.put("/{account_id}", response_model=AccountOut)
def update_account(account_id: int, payload: AccountUpdate, db: Session = Depends(get_db)):
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    if _existing_account(db, payload, account_id=account_id):
        raise HTTPException(400, "Account already exists")

    account.holder_name = payload.holder_name.strip()
    account.account_type = payload.account_type.strip()
    account.bank_name = payload.bank_name.strip()
    account.account_identifier = (
        payload.account_identifier.strip() if payload.account_identifier else None
    )
    account.label = payload.label.strip() if payload.label else None
    db.commit()
    db.refresh(account)
    return account


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: int, db: Session = Depends(get_db)):
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    if db.query(Transaction.id).filter(Transaction.account_id == account_id).first():
        raise HTTPException(400, "Cannot delete an account with transactions")
    if db.query(Upload.id).filter(Upload.account_id == account_id).first():
        raise HTTPException(400, "Cannot delete an account with uploads")
    db.delete(account)
    db.commit()
