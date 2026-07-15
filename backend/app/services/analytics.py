from collections import defaultdict

from sqlalchemy import and_, distinct, func, or_, text
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction
from app.models.transfer_link import TransferLink


def _apply_filters(
    query,
    holder: str | None,
    date_from: str | None,
    date_to: str | None,
    account_type: str | None = None,
):
    if holder and holder.lower() != "all":
        query = query.filter(func.lower(Account.holder_name) == holder.lower())

    if account_type and account_type.lower() != "all":
        query = query.filter(Account.account_type == account_type)
    if date_from:
        query = query.filter(Transaction.date >= date_from)
    if date_to:
        query = query.filter(Transaction.date <= date_to)
    return query


def _active_transactions(query):
    return query.filter(Transaction.is_active.is_(True))


def _exclude_transfer_links(query):
    return query.outerjoin(
        TransferLink,
        and_(
            (TransferLink.transaction_id_1 == Transaction.id)
            | (TransferLink.transaction_id_2 == Transaction.id),
        ),
    ).filter(TransferLink.id.is_(None))


def _analytics_category_filter():
    return or_(Category.id.is_(None), Category.exclude_from_analytics.is_(False))


def _exclude_analytics_categories(query):
    return query.outerjoin(Category).filter(_analytics_category_filter())


def _spend_query(db: Session):
    query = db.query(Transaction).join(Account)
    query = _active_transactions(query)
    query = _exclude_transfer_links(query)
    query = _exclude_analytics_categories(query)
    return query.filter(Transaction.is_credit.is_(False))


def spending_by_category(
    db: Session,
    holder: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    account_type: str | None = None,
):
    query = (
        db.query(
            Transaction.category_id,
            func.coalesce(Category.name, "Uncategorized").label("category_name"),
            func.sum(Transaction.amount).label("total"),
        )
        .select_from(Transaction)
        .join(Account)
        .outerjoin(Category)
    )
    query = _active_transactions(query)
    query = _exclude_transfer_links(query).filter(Transaction.is_credit.is_(False))
    query = query.filter(_analytics_category_filter())
    query = _apply_filters(query, holder, date_from, date_to, account_type)
    rows = query.group_by(Transaction.category_id, Category.name).all()

    grand_total = sum(r.total for r in rows) or 1
    return [
        {
            "category_id": r.category_id,
            "category_name": r.category_name,
            "total": round(r.total, 2),
            "percentage": round(r.total / grand_total * 100, 1),
        }
        for r in sorted(rows, key=lambda x: x.total, reverse=True)
    ]


def monthly_trend(
    db: Session, holder: str | None = None, months: int = 12, account_type: str | None = None
):
    query = (
        db.query(
            func.to_char(Transaction.date, "YYYY-MM").label("month"),
            Account.holder_name.label("holder_name"),
            func.sum(Transaction.amount).label("total"),
        )
        .select_from(Transaction)
        .join(Account)
    )
    query = _active_transactions(query)
    query = _exclude_transfer_links(query).filter(Transaction.is_credit.is_(False))
    query = _exclude_analytics_categories(query)
    query = _apply_filters(query, holder, None, None, account_type)
    rows = (
        query.group_by(text("1"), Account.holder_name)
        .order_by(text("1 DESC"), Account.holder_name)
        .all()
    )

    monthly: dict[str, dict[str, float]] = defaultdict(dict)
    for row in rows:
        monthly[row.month][row.holder_name] = round(row.total or 0, 2)

    ordered_months = sorted(monthly.keys(), reverse=True)[:months]

    return [
        {
            "month": month,
            "total": round(sum(monthly[month].values()), 2),
            "by_holder": monthly[month],
        }
        for month in reversed(ordered_months)
    ]


def top_merchants(
    db: Session,
    holder: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 10,
    account_type: str | None = None,
):
    query = (
        db.query(
            func.coalesce(Transaction.counterparty, Transaction.description).label("merchant"),
            func.sum(Transaction.amount).label("total"),
            func.count().label("count"),
        )
        .select_from(Transaction)
        .join(Account)
    )
    query = _active_transactions(query)
    query = _exclude_transfer_links(query).filter(Transaction.is_credit.is_(False))
    query = _exclude_analytics_categories(query)
    query = _apply_filters(query, holder, date_from, date_to, account_type)
    rows = (
        query.group_by(func.coalesce(Transaction.counterparty, Transaction.description))
        .order_by(func.sum(Transaction.amount).desc())
        .limit(limit)
        .all()
    )

    return [{"description": r.merchant, "total": round(r.total, 2), "count": r.count} for r in rows]


def card_comparison(db: Session, date_from: str | None = None, date_to: str | None = None):
    query = (
        db.query(
            Account.holder_name,
            Transaction.section,
            func.sum(Transaction.amount).label("total"),
        )
        .select_from(Transaction)
        .join(Account)
    )
    query = _active_transactions(query)
    query = _exclude_transfer_links(query).filter(Transaction.is_credit.is_(False))
    query = _exclude_analytics_categories(query)
    if date_from:
        query = query.filter(Transaction.date >= date_from)
    if date_to:
        query = query.filter(Transaction.date <= date_to)
    rows = query.group_by(Account.holder_name, Transaction.section).all()

    by_holder: dict[str, dict[str, float | str]] = {}
    international_total = 0.0
    for row in rows:
        holder = by_holder.setdefault(
            row.holder_name,
            {"holder_name": row.holder_name, "total": 0.0, "domestic": 0.0},
        )
        total = float(row.total or 0)
        if row.section == "international":
            international_total += total
        holder["total"] = float(holder["total"]) + total
        if row.section == "domestic":
            holder["domestic"] = total

    return {
        "by_holder": [
            {
                "holder_name": data["holder_name"],
                "total": round(float(data["total"]), 2),
                "domestic": round(float(data["domestic"]), 2),
            }
            for _, data in sorted(by_holder.items())
        ],
        "international_total": round(international_total, 2),
    }


def summary(
    db: Session,
    holder: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    account_type: str | None = None,
):
    query = (
        db.query(
            func.sum(Transaction.amount).label("total_spend"),
            func.count().label("transaction_count"),
            func.count(distinct(func.to_char(Transaction.date, "YYYY-MM"))).label("month_count"),
        )
        .select_from(Transaction)
        .join(Account)
    )
    query = _active_transactions(query)
    query = _exclude_transfer_links(query).filter(Transaction.is_credit.is_(False))
    query = _exclude_analytics_categories(query)
    query = _apply_filters(query, holder, date_from, date_to, account_type)
    r = query.one()

    total_spend = r.total_spend or 0
    month_count = r.month_count or 1
    avg_monthly = total_spend / month_count

    # Top category
    cat_query = (
        db.query(
            func.coalesce(Category.name, "Uncategorized").label("category_name"),
            func.sum(Transaction.amount).label("total"),
        )
        .select_from(Transaction)
        .join(Account)
        .outerjoin(Category)
    )
    cat_query = _active_transactions(cat_query)
    cat_query = _exclude_transfer_links(cat_query).filter(Transaction.is_credit.is_(False))
    cat_query = cat_query.filter(_analytics_category_filter())
    cat_query = _apply_filters(cat_query, holder, date_from, date_to, account_type)
    top_cat = (
        cat_query.group_by(Transaction.category_id, Category.name)
        .order_by(func.sum(Transaction.amount).desc())
        .first()
    )

    return {
        "total_spend": round(total_spend, 2),
        "avg_monthly_spend": round(avg_monthly, 2),
        "top_category": top_cat.category_name if top_cat else None,
        "transaction_count": r.transaction_count,
        "month_count": month_count,
    }
