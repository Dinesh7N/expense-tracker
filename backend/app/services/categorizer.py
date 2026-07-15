from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.category import Category, CategoryRule
from app.services.llm_client import LLMClient


@dataclass
class CategorizationContext:
    rules: list[CategoryRule]
    categories: list[Category] | None = None
    llm: LLMClient = field(default_factory=LLMClient)

    @classmethod
    def load(cls, db: Session) -> CategorizationContext:
        return cls(rules=db.query(CategoryRule).all())

    def get_categories(self, db: Session) -> list[Category]:
        if self.categories is None:
            self.categories = db.query(Category).order_by(Category.name).all()
        return self.categories

    def category_name(self, db: Session, category_id: int) -> str | None:
        categories = self.get_categories(db)
        category = next((item for item in categories if item.id == category_id), None)
        return category.name if category else None


def auto_categorize(
    description: str,
    db: Session,
    counterparty: str | None = None,
    context: CategorizationContext | None = None,
) -> int | None:
    """Match merchant text against category rules in priority order."""
    haystacks = [text.lower() for text in (counterparty, description) if text]
    context = context or CategorizationContext.load(db)
    for rule in context.rules:
        keyword = rule.keyword.lower()
        if any(keyword in haystack for haystack in haystacks):
            return rule.category_id

    merchant = counterparty or description
    if not merchant or not context.llm.is_enabled():
        return None

    categories = context.get_categories(db)
    mapping = context.llm.categorize([merchant], [category.name for category in categories])
    category_name = mapping.get(merchant)
    if not category_name:
        return None

    category = next((item for item in categories if item.name == category_name), None)
    return category.id if category else None
