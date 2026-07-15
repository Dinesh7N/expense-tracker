from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, subqueryload

from app.database import get_db
from app.models.category import Category, CategoryRule
from app.schemas.category import (
    CategoryCreate,
    CategoryOut,
    CategoryRuleCreate,
    CategoryRuleOut,
    CategoryUpdate,
    CategoryWithRulesOut,
)

router = APIRouter(prefix="/api/categories", tags=["categories"])


@router.get("", response_model=list[CategoryWithRulesOut])
def list_categories(db: Session = Depends(get_db)):
    """List top-level categories with their children (subcategories) nested."""
    return (
        db.query(Category)
        .options(
            subqueryload(Category.children).subqueryload(Category.rules),
            subqueryload(Category.rules),
        )
        .filter(Category.parent_id.is_(None))
        .order_by(Category.name)
        .all()
    )


@router.get("/flat", response_model=list[CategoryOut])
def list_categories_flat(db: Session = Depends(get_db)):
    """List all categories in a flat list (including subcategories)."""
    return db.query(Category).order_by(Category.name).all()


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    if db.query(Category).filter(Category.name == payload.name).first():
        raise HTTPException(400, "Category already exists")
    if payload.parent_id is not None:
        if not db.get(Category, payload.parent_id):
            raise HTTPException(400, "Parent category not found")
    cat = Category(
        name=payload.name,
        icon=payload.icon,
        parent_id=payload.parent_id,
        exclude_from_analytics=payload.exclude_from_analytics,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, payload: CategoryUpdate, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(404, "Category not found")
    if payload.parent_id is not None and payload.parent_id == category_id:
        raise HTTPException(400, "Category cannot be its own parent")
    cat.name = payload.name
    cat.icon = payload.icon
    cat.parent_id = payload.parent_id
    cat.exclude_from_analytics = payload.exclude_from_analytics
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(404, "Category not found")
    db.delete(cat)
    db.commit()


# --- Category Rules ---


@router.get("/rules", response_model=list[CategoryRuleOut])
def list_rules(db: Session = Depends(get_db)):
    return db.query(CategoryRule).order_by(CategoryRule.keyword).all()


@router.post("/rules", response_model=CategoryRuleOut, status_code=201)
def create_rule(payload: CategoryRuleCreate, db: Session = Depends(get_db)):
    keyword = payload.keyword.strip().lower()
    if db.query(CategoryRule).filter(CategoryRule.keyword.ilike(keyword)).first():
        raise HTTPException(400, "Rule for this keyword already exists")
    if not db.get(Category, payload.category_id):
        raise HTTPException(400, "Category not found")
    rule = CategoryRule(keyword=keyword, category_id=payload.category_id)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(CategoryRule, rule_id)
    if not rule:
        raise HTTPException(404, "Rule not found")
    db.delete(rule)
    db.commit()
