from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import analytics

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/spending-by-category")
def get_spending_by_category(
    card: str | None = Query(None),
    account_type: str | None = Query(None),
    date_from: str | None = Query(None, alias="from"),
    date_to: str | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
):
    return analytics.spending_by_category(db, card, date_from, date_to, account_type)


@router.get("/monthly-trend")
def get_monthly_trend(
    card: str | None = Query(None),
    account_type: str | None = Query(None),
    months: int = Query(12),
    db: Session = Depends(get_db),
):
    return analytics.monthly_trend(db, card, months, account_type)


@router.get("/top-merchants")
def get_top_merchants(
    card: str | None = Query(None),
    account_type: str | None = Query(None),
    date_from: str | None = Query(None, alias="from"),
    date_to: str | None = Query(None, alias="to"),
    limit: int = Query(10),
    db: Session = Depends(get_db),
):
    return analytics.top_merchants(db, card, date_from, date_to, limit, account_type)


@router.get("/card-comparison")
def get_card_comparison(
    date_from: str | None = Query(None, alias="from"),
    date_to: str | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
):
    return analytics.card_comparison(db, date_from, date_to)


@router.get("/summary")
def get_summary(
    card: str | None = Query(None),
    account_type: str | None = Query(None),
    date_from: str | None = Query(None, alias="from"),
    date_to: str | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
):
    return analytics.summary(db, card, date_from, date_to, account_type)
