"""Seed the database with reusable default categories and keyword rules."""

from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models.category import Category, CategoryRule

DEFAULT_CATEGORIES = [
    ("Groceries", None),
    ("Dining", None),
    ("Food Delivery", None),
    ("Shopping", None),
    ("Subscriptions", None),
    ("Fuel", None),
    ("Travel", None),
    ("Entertainment", None),
    ("Utilities", None),
    ("Health & Pharmacy", None),
    ("Education", None),
    ("Insurance", None),
    ("EMI/Loans", None),
    ("Government/Tax", None),
    ("Other", None),
]

DEFAULT_RULES = {
    "Food Delivery": ["swiggy", "zomato", "dunzo"],
    "Groceries": ["bigbasket", "dmart", "zepto", "blinkit", "jiomart", "nature basket"],
    "Shopping": ["amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho", "croma"],
    "Subscriptions": [
        "netflix",
        "spotify",
        "chatgpt",
        "claude",
        "openai",
        "hotstar",
        "youtube",
        "apple.com",
        "icloud",
    ],
    "Travel": ["uber", "ola", "rapido", "irctc", "makemytrip", "goibibo", "cleartrip", "redbus"],
    "Fuel": ["indian oil", "hp petrol", "bharat petroleum", "shell"],
    "Dining": [
        "starbucks",
        "mcdonald",
        "kfc",
        "domino",
        "pizza hut",
        "burger king",
        "cafe coffee day",
        "chaayos",
    ],
    "Health & Pharmacy": ["apollo", "pharmeasy", "netmeds", "1mg", "practo"],
    "Utilities": ["jio", "airtel", "vodafone", "bsnl", "tata power", "mahanagar gas"],
    "Entertainment": ["bookmyshow", "pvr", "inox"],
    "Insurance": ["lic", "acko"],
    "Education": ["udemy", "coursera"],
}


def seed_default_categories(db: Session) -> None:
    category_ids: dict[str, int] = {}
    for name, icon in DEFAULT_CATEGORIES:
        category = db.query(Category).filter(Category.name == name).first()
        if category is None:
            category = Category(name=name, icon=icon)
            db.add(category)
            db.flush()
        category_ids[name] = category.id

    for category_name, keywords in DEFAULT_RULES.items():
        category_id = category_ids.get(category_name)
        if category_id is None:
            continue
        for keyword in keywords:
            exists = db.query(CategoryRule).filter(CategoryRule.keyword == keyword).first()
            if not exists:
                db.add(CategoryRule(keyword=keyword, category_id=category_id))


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_categories(db)
        db.commit()
        print("Default categories and rules seeded.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
