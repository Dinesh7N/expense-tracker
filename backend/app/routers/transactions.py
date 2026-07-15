from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.account import Account
from app.models.category import Category, CategoryRule
from app.models.transaction import Transaction
from app.schemas.transaction import (
    BulkCategoryUpdate,
    TagAndLearnRequest,
    TagAndLearnResponse,
    TransactionOut,
    TransactionUpdate,
)

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


def _serialize_transaction(transaction: Transaction) -> TransactionOut:
    return TransactionOut(
        id=transaction.id,
        date=transaction.date,
        description=transaction.description,
        amount=float(transaction.amount),
        is_credit=transaction.is_credit,
        transaction_type=transaction.transaction_type,
        payment_method=transaction.payment_method,
        account_id=transaction.account_id,
        account_holder=transaction.account.holder_name if transaction.account else None,
        account_type=transaction.account.account_type if transaction.account else None,
        bank_name=transaction.account.bank_name if transaction.account else None,
        category_id=transaction.category_id,
        category_name=transaction.category.name if transaction.category else None,
        section=transaction.section,
        counterparty=transaction.counterparty,
        reference_number=transaction.reference_number,
        balance_after=float(transaction.balance_after)
        if transaction.balance_after is not None
        else None,
        upload_id=transaction.upload_id,
    )


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    holder: str | None = Query(None),
    account_type: str | None = Query(None),
    category_id: int | None = Query(None),
    section: str | None = Query(None),
    payment_method: str | None = Query(None),
    transaction_type: str | None = Query(None),
    search: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    limit: int = Query(500, le=5000),
    offset: int = Query(0),
    db: Session = Depends(get_db),
):
    query = db.query(Transaction).options(
        joinedload(Transaction.account), joinedload(Transaction.category)
    )
    query = query.filter(Transaction.is_active.is_(True))
    account_joined = False

    if holder and holder.lower() != "all":
        query = query.join(Account).filter(Account.holder_name.ilike(holder))
        account_joined = True
    if account_type and account_type.lower() != "all":
        if not account_joined:
            query = query.join(Account)
        query = query.filter(Account.account_type == account_type)
    if category_id is not None:
        query = query.filter(Transaction.category_id == category_id)
    if section:
        query = query.filter(Transaction.section == section)
    if payment_method:
        query = query.filter(Transaction.payment_method == payment_method)
    if transaction_type:
        query = query.filter(Transaction.transaction_type == transaction_type)
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            Transaction.description.ilike(search_term)
            | Transaction.counterparty.ilike(search_term)
            | Transaction.reference_number.ilike(search_term)
        )
    if date_from:
        query = query.filter(Transaction.date >= date_from)
    if date_to:
        query = query.filter(Transaction.date <= date_to)

    rows = query.order_by(Transaction.date.desc()).offset(offset).limit(limit).all()
    return [_serialize_transaction(transaction) for transaction in rows]


@router.patch("/bulk", response_model=dict)
def bulk_update_category(payload: BulkCategoryUpdate, db: Session = Depends(get_db)):
    if payload.category_id is not None and db.get(Category, payload.category_id) is None:
        raise HTTPException(400, "Category not found")
    count = (
        db.query(Transaction)
        .filter(Transaction.is_active.is_(True))
        .filter(Transaction.id.in_(payload.transaction_ids))
        .update({Transaction.category_id: payload.category_id}, synchronize_session="fetch")
    )
    db.commit()
    return {"updated": count}


@router.patch("/{transaction_id}", response_model=TransactionOut)
def update_transaction(
    transaction_id: int, payload: TransactionUpdate, db: Session = Depends(get_db)
):
    txn = db.get(
        Transaction,
        transaction_id,
        options=[joinedload(Transaction.account), joinedload(Transaction.category)],
    )
    if not txn:
        raise HTTPException(404, "Transaction not found")
    if not txn.is_active:
        raise HTTPException(404, "Transaction not found")
    if "category_id" in payload.model_fields_set:
        txn.category_id = payload.category_id
    if "description" in payload.model_fields_set:
        if not payload.description or not payload.description.strip():
            raise HTTPException(400, "Description cannot be empty")
        txn.description = payload.description.strip()
    db.commit()
    db.refresh(txn)
    return _serialize_transaction(txn)


@router.delete("/{transaction_id}", status_code=204)
def delete_transaction(transaction_id: int, db: Session = Depends(get_db)):
    txn = db.get(Transaction, transaction_id)
    if not txn or not txn.is_active:
        raise HTTPException(404, "Transaction not found")
    txn.is_active = False
    db.commit()


@router.post("/{transaction_id}/tag", response_model=TagAndLearnResponse)
def tag_and_learn(transaction_id: int, payload: TagAndLearnRequest, db: Session = Depends(get_db)):
    """Assign a category to a transaction AND create a keyword rule so future
    transactions with the same merchant are auto-categorized.

    Also retroactively applies the new rule to all matching uncategorized transactions.
    """
    txn = db.get(Transaction, transaction_id)
    if not txn:
        raise HTTPException(404, "Transaction not found")
    if not txn.is_active:
        raise HTTPException(404, "Transaction not found")
    if not db.get(Category, payload.category_id):
        raise HTTPException(400, "Category not found")

    # Determine keyword for the rule
    keyword = payload.keyword
    if not keyword:
        # Use counterparty if available, otherwise extract merchant from description
        keyword = txn.counterparty or txn.description.split(" Value Dt")[0].split(" Ref ")[0]
    keyword = keyword.strip().lower()

    if not keyword or len(keyword) < 2:
        raise HTTPException(400, "Could not derive a keyword from this transaction")

    # Assign category to this transaction
    txn.category_id = payload.category_id

    # Create rule if it doesn't exist, or update existing
    existing_rule = db.query(CategoryRule).filter(CategoryRule.keyword == keyword).first()
    if existing_rule:
        existing_rule.category_id = payload.category_id
    else:
        db.add(CategoryRule(keyword=keyword, category_id=payload.category_id))
    db.flush()

    # Retroactively apply to all uncategorized transactions matching this keyword
    search_term = f"%{keyword}%"
    matched = (
        db.query(Transaction)
        .filter(Transaction.is_active.is_(True))
        .filter(Transaction.category_id.is_(None))
        .filter(Transaction.id != transaction_id)
        .filter(
            Transaction.counterparty.ilike(search_term)
            | Transaction.description.ilike(search_term)
        )
        .update({Transaction.category_id: payload.category_id}, synchronize_session="fetch")
    )

    db.commit()
    return TagAndLearnResponse(
        transaction_id=transaction_id,
        category_id=payload.category_id,
        rule_keyword=keyword,
        matched_count=matched,
    )
