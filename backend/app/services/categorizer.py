from sqlalchemy.orm import Session

from app.models.category import Category, CategoryRule
from app.services.llm_client import LLMClient


def auto_categorize(description: str, db: Session, counterparty: str | None = None) -> int | None:
    """Match merchant text against category rules in priority order."""
    haystacks = [text.lower() for text in (counterparty, description) if text]
    rules = db.query(CategoryRule).all()
    for rule in rules:
        keyword = rule.keyword.lower()
        if any(keyword in haystack for haystack in haystacks):
            return rule.category_id

    llm = LLMClient()
    merchant = counterparty or description
    if not merchant or not llm.is_enabled():
        return None

    categories = db.query(Category).order_by(Category.name).all()
    mapping = llm.categorize([merchant], [category.name for category in categories])
    category_name = mapping.get(merchant)
    if not category_name:
        return None

    category = next((item for item in categories if item.name == category_name), None)
    return category.id if category else None
    return None
