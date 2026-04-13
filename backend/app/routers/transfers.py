from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.transfer_link import TransferLink
from app.routers.transactions import _serialize_transaction
from app.schemas.transfer import (
    TransferCandidate,
    TransferDetectRequest,
    TransferDetectResponse,
    TransferLinkCreate,
    TransferLinkOut,
)

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


def _serialize_link(link: TransferLink) -> TransferLinkOut:
    return TransferLinkOut(
        id=link.id,
        transaction_1=_serialize_transaction(link.transaction_1),
        transaction_2=_serialize_transaction(link.transaction_2),
        link_type=link.link_type,
        created_at=link.created_at,
    )


def _normalized_pair(transaction_id_1: int, transaction_id_2: int) -> tuple[int, int]:
    if transaction_id_1 == transaction_id_2:
        raise HTTPException(400, "Transfer link requires two different transactions")
    if transaction_id_1 < transaction_id_2:
        return transaction_id_1, transaction_id_2
    return transaction_id_2, transaction_id_1


def _reset_transaction_type_if_unlinked(db: Session, transaction: Transaction) -> None:
    has_other_link = (
        db.query(TransferLink.id)
        .filter(
            (TransferLink.transaction_id_1 == transaction.id)
            | (TransferLink.transaction_id_2 == transaction.id)
        )
        .first()
    )
    if has_other_link:
        return
    transaction.transaction_type = "income" if transaction.is_credit else "spend"


@router.post("/detect", response_model=TransferDetectResponse)
def detect_transfers(payload: TransferDetectRequest, db: Session = Depends(get_db)):
    accounts = db.query(Account).filter(Account.account_identifier.is_not(None)).all()
    identifier_map = {
        account.id: account.account_identifier.strip().lower()
        for account in accounts
        if account.account_identifier and account.account_identifier.strip()
    }

    if not identifier_map:
        return TransferDetectResponse(candidates=[])

    linked_transaction_ids = {
        transaction_id
        for (transaction_id,) in db.query(TransferLink.transaction_id_1).union(
            db.query(TransferLink.transaction_id_2)
        )
    }

    query = db.query(Transaction).options(
        joinedload(Transaction.account),
        joinedload(Transaction.category),
    )
    query = query.filter(Transaction.is_active.is_(True))
    if payload.date_from:
        query = query.filter(Transaction.date >= payload.date_from)
    if payload.date_to:
        query = query.filter(Transaction.date <= payload.date_to)
    if linked_transaction_ids:
        query = query.filter(Transaction.id.notin_(linked_transaction_ids))

    transactions = query.order_by(Transaction.date, Transaction.id).all()
    credits_by_account: dict[int, list[Transaction]] = {}
    for transaction in transactions:
        if transaction.is_credit:
            credits_by_account.setdefault(transaction.account_id, []).append(transaction)

    seen_pairs: set[tuple[int, int]] = set()
    candidates: list[TransferCandidate] = []

    for debit in transactions:
        if debit.is_credit:
            continue

        searchable = " ".join(
            value.strip().lower()
            for value in (debit.description, debit.counterparty, debit.reference_number)
            if value and value.strip()
        )
        if not searchable:
            continue

        for target_account_id, identifier in identifier_map.items():
            if target_account_id == debit.account_id or identifier not in searchable:
                continue

            credits = credits_by_account.get(target_account_id, [])
            for credit in credits:
                if credit.amount != debit.amount:
                    continue
                if abs((credit.date - debit.date).days) > 3:
                    continue

                pair = _normalized_pair(debit.id, credit.id)
                if pair in seen_pairs:
                    continue

                seen_pairs.add(pair)
                candidates.append(
                    TransferCandidate(
                        debit_transaction=_serialize_transaction(debit),
                        credit_transaction=_serialize_transaction(credit),
                        matched_account_identifier=identifier,
                    )
                )

    return TransferDetectResponse(candidates=candidates)


@router.post("/link", response_model=TransferLinkOut, status_code=201)
def create_transfer_link(payload: TransferLinkCreate, db: Session = Depends(get_db)):
    transaction_id_1, transaction_id_2 = _normalized_pair(
        payload.transaction_id_1, payload.transaction_id_2
    )
    transaction_1 = db.get(
        Transaction,
        transaction_id_1,
        options=[joinedload(Transaction.account), joinedload(Transaction.category)],
    )
    transaction_2 = db.get(
        Transaction,
        transaction_id_2,
        options=[joinedload(Transaction.account), joinedload(Transaction.category)],
    )
    if not transaction_1 or not transaction_2:
        raise HTTPException(404, "Transaction not found")
    if not transaction_1.is_active or not transaction_2.is_active:
        raise HTTPException(404, "Transaction not found")

    existing_link = (
        db.query(TransferLink)
        .filter(
            TransferLink.transaction_id_1 == transaction_id_1,
            TransferLink.transaction_id_2 == transaction_id_2,
        )
        .first()
    )
    if existing_link:
        raise HTTPException(400, "Transfer link already exists")

    link = TransferLink(
        transaction_id_1=transaction_id_1,
        transaction_id_2=transaction_id_2,
        link_type=payload.link_type,
    )
    transaction_1.transaction_type = "transfer"
    transaction_2.transaction_type = "transfer"
    db.add(link)
    db.commit()
    link = db.get(
        TransferLink,
        link.id,
        options=[
            joinedload(TransferLink.transaction_1).joinedload(Transaction.account),
            joinedload(TransferLink.transaction_1).joinedload(Transaction.category),
            joinedload(TransferLink.transaction_2).joinedload(Transaction.account),
            joinedload(TransferLink.transaction_2).joinedload(Transaction.category),
        ],
    )
    return _serialize_link(link)


@router.get("/links", response_model=list[TransferLinkOut])
def list_transfer_links(db: Session = Depends(get_db)):
    links = (
        db.query(TransferLink)
        .options(
            joinedload(TransferLink.transaction_1).joinedload(Transaction.account),
            joinedload(TransferLink.transaction_1).joinedload(Transaction.category),
            joinedload(TransferLink.transaction_2).joinedload(Transaction.account),
            joinedload(TransferLink.transaction_2).joinedload(Transaction.category),
        )
        .filter(TransferLink.transaction_1.has(Transaction.is_active.is_(True)))
        .filter(TransferLink.transaction_2.has(Transaction.is_active.is_(True)))
        .order_by(TransferLink.created_at.desc(), TransferLink.id.desc())
        .all()
    )
    return [_serialize_link(link) for link in links]


@router.delete("/links/{link_id}", status_code=204)
def delete_transfer_link(link_id: int, db: Session = Depends(get_db)):
    link = (
        db.query(TransferLink)
        .options(
            joinedload(TransferLink.transaction_1),
            joinedload(TransferLink.transaction_2),
        )
        .filter(TransferLink.id == link_id)
        .first()
    )
    if not link:
        raise HTTPException(404, "Transfer link not found")

    transaction_1 = link.transaction_1
    transaction_2 = link.transaction_2
    db.delete(link)
    db.flush()
    _reset_transaction_type_if_unlinked(db, transaction_1)
    _reset_transaction_type_if_unlinked(db, transaction_2)
    db.commit()
