import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import UPLOAD_DIR
from app.database import get_db
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.upload import Upload
from app.schemas.upload import (
    IngestResponse,
    ParsedTransaction,
    UploadConfirmRequest,
    UploadOut,
    UploadPreviewResponse,
)
from app.services.categorizer import CategorizationContext, auto_categorize
from app.services.parser_registry import registry

router = APIRouter(prefix="/api/uploads", tags=["uploads"])

SOURCE_ACCOUNT_DEFAULTS = {
    "hdfc_cc": {"account_type": "credit_card", "bank_name": "HDFC"},
    "hdfc_bank": {"account_type": "savings", "bank_name": "HDFC"},
    "sbi_bank": {"account_type": "savings", "bank_name": "SBI"},
    "kotak_bank": {"account_type": "savings", "bank_name": "Kotak"},
}


def _parse_pdf(
    file: UploadFile,
    source_type: str,
    password: str | None,
    account: Account | None = None,
    persist_file: bool = False,
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are accepted")

    try:
        parser = registry.get(source_type)
    except KeyError as error:
        raise HTTPException(400, str(error)) from error

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)

    try:
        result = parser.parse(
            tmp_path,
            password=password,
            holder_name=account.holder_name if account else None,
            account_identifier=account.account_identifier if account else None,
        )
        if persist_file:
            final_path = UPLOAD_DIR / f"{result.file_hash}.pdf"
            if not final_path.exists():
                shutil.move(str(tmp_path), str(final_path))
                tmp_path = final_path
        return result
    except Exception as error:
        raise HTTPException(422, f"Failed to parse PDF: {error}") from error
    finally:
        if tmp_path.exists() and not tmp_path.is_relative_to(UPLOAD_DIR):
            tmp_path.unlink(missing_ok=True)


def _get_account(db: Session, account_id: int | None) -> Account | None:
    if account_id is None:
        return None
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(400, "Account not found")
    return account


def _resolve_account_id(
    db: Session, source_type: str, holder_name: str, account_id: int | None = None
) -> int:
    if account_id is not None:
        if not db.get(Account, account_id):
            raise HTTPException(400, "Account not found")
        return account_id

    defaults = SOURCE_ACCOUNT_DEFAULTS.get(source_type)
    if defaults is None:
        raise HTTPException(400, f"Unsupported source type: {source_type}")

    query = (
        db.query(Account)
        .filter(Account.account_type == defaults["account_type"])
        .filter(Account.bank_name == defaults["bank_name"])
    )
    candidates = query.all()
    normalized_holder = " ".join(holder_name.split()).strip().lower()
    account = next(
        (
            candidate
            for candidate in candidates
            if candidate.holder_name.lower() == normalized_holder
            or candidate.holder_name.lower() in normalized_holder
            or normalized_holder in candidate.holder_name.lower()
        ),
        None,
    )
    if account is None:
        raise HTTPException(400, f"No account configured for {holder_name} and {source_type}")
    return account.id


def _categorized_transaction(
    db: Session, parsed_txn, context: CategorizationContext
) -> ParsedTransaction:
    category_id = auto_categorize(
        parsed_txn.description,
        db,
        counterparty=parsed_txn.counterparty,
        context=context,
    )
    category_name = context.category_name(db, category_id) if category_id is not None else None

    return ParsedTransaction(
        date=parsed_txn.date,
        description=parsed_txn.description,
        amount=parsed_txn.amount,
        card_holder=parsed_txn.card_holder,
        section=parsed_txn.section,
        is_credit=parsed_txn.is_credit,
        transaction_type=parsed_txn.transaction_type,
        payment_method=parsed_txn.payment_method,
        counterparty=parsed_txn.counterparty,
        reference_number=parsed_txn.reference_number,
        balance_after=parsed_txn.balance_after,
        suggested_category_id=category_id,
        suggested_category_name=category_name,
    )


def _create_upload_record(db: Session, payload: UploadConfirmRequest) -> Upload:
    upload = Upload(
        filename=payload.filename,
        file_hash=payload.file_hash,
        source_type=payload.source_type,
        account_id=payload.account_id,
        statement_month=payload.statement_month,
        statement_from=payload.statement_from,
        statement_to=payload.statement_to,
        transaction_count=len(payload.transactions),
    )
    db.add(upload)
    db.flush()

    account_id_cache: dict[tuple[str, str, int | None], int] = {}
    for transaction in payload.transactions:
        cache_key = (payload.source_type, transaction.card_holder, payload.account_id)
        if cache_key not in account_id_cache:
            account_id_cache[cache_key] = _resolve_account_id(
                db,
                payload.source_type,
                transaction.card_holder,
                account_id=payload.account_id,
            )
        db.add(
            Transaction(
                date=transaction.date,
                description=transaction.description,
                amount=transaction.amount,
                is_credit=transaction.is_credit,
                transaction_type=transaction.transaction_type,
                payment_method=transaction.payment_method,
                account_id=account_id_cache[cache_key],
                category_id=transaction.suggested_category_id,
                section=transaction.section,
                counterparty=transaction.counterparty,
                reference_number=transaction.reference_number,
                balance_after=transaction.balance_after,
                upload_id=upload.id,
            )
        )

    db.commit()
    db.refresh(upload)
    return upload


@router.post("/preview", response_model=UploadPreviewResponse)
def preview_upload(
    file: UploadFile = File(...),
    source_type: str = Form(...),
    password: str | None = Form(None),
    account_id: int | None = Form(None),
    db: Session = Depends(get_db),
):
    account = _get_account(db, account_id)
    result = _parse_pdf(
        file,
        source_type,
        password,
        account=account if source_type != "hdfc_cc" else None,
    )
    duplicate = db.query(Upload).filter(Upload.file_hash == result.file_hash).first() is not None

    sections: dict[str, list[ParsedTransaction]] = {}
    categorization_context = CategorizationContext.load(db)
    for section_name, transactions in result.sections.items():
        sections[section_name] = [
            _categorized_transaction(db, transaction, categorization_context)
            for transaction in transactions
        ]

    return UploadPreviewResponse(
        filename=file.filename,
        file_hash=result.file_hash,
        source_type=source_type,
        statement_month=result.statement_month,
        sections=sections,
        total_transactions=sum(len(items) for items in sections.values()),
        duplicate=duplicate,
    )


@router.post("/confirm", response_model=UploadOut)
def confirm_upload(payload: UploadConfirmRequest, db: Session = Depends(get_db)):
    if db.query(Upload).filter(Upload.file_hash == payload.file_hash).first():
        raise HTTPException(409, "This statement has already been uploaded")
    return _create_upload_record(db, payload)


@router.post("/ingest", response_model=IngestResponse)
def ingest_upload(
    file: UploadFile = File(...),
    source_type: str = Form(...),
    password: str | None = Form(None),
    account_id: int | None = Form(None),
    db: Session = Depends(get_db),
):
    account = _get_account(db, account_id)
    result = _parse_pdf(
        file,
        source_type,
        password,
        account=account if source_type != "hdfc_cc" else None,
        persist_file=True,
    )
    if db.query(Upload).filter(Upload.file_hash == result.file_hash).first():
        raise HTTPException(409, "This statement has already been uploaded")

    categorization_context = CategorizationContext.load(db)
    parsed_transactions = [
        _categorized_transaction(db, transaction, categorization_context)
        for transactions in result.sections.values()
        for transaction in transactions
    ]
    upload = _create_upload_record(
        db,
        UploadConfirmRequest(
            filename=file.filename or f"{result.file_hash}.pdf",
            file_hash=result.file_hash,
            source_type=source_type,
            account_id=account_id,
            statement_month=result.statement_month,
            transactions=parsed_transactions,
        ),
    )

    return IngestResponse(
        upload_id=upload.id,
        transaction_count=len(parsed_transactions),
        statement_month=upload.statement_month,
        uncategorized_count=sum(
            1 for transaction in parsed_transactions if transaction.suggested_category_id is None
        ),
        status="success",
    )


@router.get("", response_model=list[UploadOut])
def list_uploads(db: Session = Depends(get_db)):
    return db.query(Upload).order_by(Upload.uploaded_at.desc()).all()


@router.delete("/{upload_id}", status_code=204)
def delete_upload(upload_id: int, db: Session = Depends(get_db)):
    upload = db.get(Upload, upload_id)
    if not upload:
        raise HTTPException(404, "Upload not found")
    db.delete(upload)
    db.commit()
