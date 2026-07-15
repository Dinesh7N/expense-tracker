"""Generate categories from transaction data using batched LLM calls.

Strategy:
1. Extract unique merchant/description strings
2. Batch them (~50 per LLM call) for category assignment
3. Create Category records and CategoryRule keyword mappings
"""

import json
import os
import re
import sys

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.category import Category, CategoryRule
from app.models.transaction import Transaction


def extract_merchant_key(description: str, counterparty: str | None, section: str | None) -> str:
    """Extract a clean merchant key for categorization."""
    if section in ("domestic", "international"):
        # CC transactions: description IS the merchant
        return description.strip()

    if counterparty:
        return counterparty.strip()

    # Bank transactions: clean narration to get merchant
    desc = description.strip()
    # Remove Value Dt, Ref suffixes
    desc = re.split(r"\s+Value Dt\b", desc)[0]
    desc = re.split(r"\s+Ref\s+", desc)[0]
    return desc.strip()


def normalize_merchant(merchant: str) -> str:
    """Normalize merchant name for dedup (lowercase, strip optional suffixes/whitespace)."""
    m = merchant.lower().strip()
    configured_suffixes = [
        suffix.strip()
        for suffix in os.getenv("MERCHANT_LOCATION_SUFFIXES", "").split(",")
        if suffix.strip()
    ]
    if configured_suffixes:
        suffix_pattern = "|".join(re.escape(suffix.lower()) for suffix in configured_suffixes)
        m = re.sub(rf"\s*({suffix_pattern})\s*$", "", m, flags=re.IGNORECASE)
    m = re.sub(r"\s+", " ", m).strip()
    return m


def get_unique_merchants(db: Session, min_amount: float = 1000.0) -> dict[str, list[str]]:
    """Get unique merchants grouped by normalized key. Returns {normalized: [original_keys]}."""
    txns = db.query(
        Transaction.description, Transaction.counterparty,
        Transaction.section, Transaction.payment_method,
    ).filter(Transaction.amount >= min_amount).all()

    grouped: dict[str, set[str]] = {}
    for desc, cp, section, pm in txns:
        key = extract_merchant_key(desc, cp, section)
        norm = normalize_merchant(key)
        if norm not in grouped:
            grouped[norm] = set()
        grouped[norm].add(key)

    return {k: sorted(v) for k, v in grouped.items()}


def batch_categorize_llm(merchants: list[str], batch_size: int = 50) -> dict[str, str]:
    """Call LLM in batches to categorize merchants. Returns {merchant: category_name}."""
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    api_key = os.getenv("LLM_API_KEY", "")

    if not provider or not api_key:
        print("ERROR: LLM_PROVIDER and LLM_API_KEY must be set in .env")
        sys.exit(1)

    all_results: dict[str, str] = {}
    batches = [merchants[i:i + batch_size] for i in range(0, len(merchants), batch_size)]

    print(f"Categorizing {len(merchants)} merchants in {len(batches)} batches...")

    for i, batch in enumerate(batches):
        print(f"  Batch {i + 1}/{len(batches)} ({len(batch)} merchants)...", end=" ", flush=True)
        prompt = _build_prompt(batch)

        try:
            if provider == "openai":
                result = _call_openai(prompt, model, api_key)
            elif provider == "anthropic":
                result = _call_anthropic(prompt, model, api_key)
            else:
                print(f"Unsupported provider: {provider}")
                continue

            all_results.update(result)
            print(f"OK ({len(result)} categorized)")
        except Exception as e:
            print(f"ERROR: {e}")

    return all_results


def _build_prompt(merchants: list[str]) -> str:
    return f"""Categorize each merchant/transaction description into exactly one category.

Use these category names (create new ones only if none fit):
- Groceries (supermarkets, bigbasket, blinkit, vegetables, fruits, meat, fish)
- Food & Dining (restaurants, swiggy, zomato, cafes, street food, dineout)
- Fuel (petrol, diesel, HP, BPCL, Indian Oil)
- Shopping (clothing, electronics, amazon, flipkart, myntra, lifestyle, home goods)
- Entertainment (movies, events, subscriptions, netflix, spotify, bookmyshow)
- Health & Medical (hospitals, pharmacies, diagnostics, doctors)
- Transport (uber, ola, auto, cab, metro, irctc, flights, tolls)
- Utilities (electricity, water, gas, internet, phone, DTH, maintenance)
- EMI & Loans (EMI payments, loan repayments, bajaj finserv)
- Insurance (life, health, vehicle insurance premiums)
- Transfers (personal transfers, UPI to individuals, self-transfers)
- Salary & Income (salary credits, dividends, interest, rental income, REIT)
- Kids & Baby (toys, baby products, kids clothing, funcity, hamleys)
- Beauty & Wellness (salon, spa, grooming, skincare)
- Education (courses, books, school/college fees)
- Household (cleaning, pest control, repairs, house maintenance, mygate)
- Pets (pet food, vet, pet supplies)
- Travel (hotels, booking, flights, travel packages)
- ATM (cash withdrawals)
- Bank Charges (card fees, service charges, GST on charges)
- Other

Return ONLY a JSON object mapping each merchant to its category. No explanation.

Merchants:
{json.dumps(merchants, indent=2)}"""


def _call_openai(prompt: str, model: str, api_key: str) -> dict[str, str]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0,
        max_completion_tokens=4096,
    )
    return json.loads(response.choices[0].message.content)


def _call_anthropic(prompt: str, model: str, api_key: str) -> dict[str, str]:
    from anthropic import Anthropic

    client = Anthropic(api_key=api_key)
    response = client.messages.create(
        model=model,
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(
        block.text for block in response.content if getattr(block, "type", "") == "text"
    )
    # Extract JSON from response (may have markdown wrapping)
    json_match = re.search(r"\{[\s\S]*\}", text)
    if json_match:
        return json.loads(json_match.group())
    return json.loads(text)


def create_categories_and_rules(
    db: Session,
    llm_results: dict[str, str],
    merchant_groups: dict[str, list[str]],
) -> tuple[int, int]:
    """Create Category and CategoryRule records. Returns (categories_created, rules_created)."""
    # Collect all category names
    category_names = set(llm_results.values())
    categories_created = 0
    rules_created = 0

    # Create categories
    for name in sorted(category_names):
        existing = db.query(Category).filter(Category.name == name).first()
        if not existing:
            db.add(Category(name=name))
            categories_created += 1
    db.flush()

    # Build name -> id lookup
    cat_lookup = {c.name: c.id for c in db.query(Category).all()}

    # Create rules: for each merchant the LLM categorized, create keyword rules
    for merchant, category_name in llm_results.items():
        category_id = cat_lookup.get(category_name)
        if not category_id:
            continue

        # Use the normalized merchant as the keyword
        norm = normalize_merchant(merchant)
        # Also create rules for original variants
        keywords = {norm}
        if norm in merchant_groups:
            for original in merchant_groups[norm]:
                keywords.add(original.lower().strip())

        for keyword in keywords:
            if not keyword or len(keyword) < 3:
                continue
            existing = db.query(CategoryRule).filter(CategoryRule.keyword == keyword).first()
            if not existing:
                db.add(CategoryRule(keyword=keyword, category_id=category_id))
                rules_created += 1

    db.commit()
    return categories_created, rules_created


def apply_categories(db: Session) -> int:
    """Apply category rules to all uncategorized transactions."""
    rules = db.query(CategoryRule).all()
    if not rules:
        return 0

    uncategorized = db.query(Transaction).filter(Transaction.category_id.is_(None)).all()
    categorized = 0

    for txn in uncategorized:
        haystacks = [
            text.lower()
            for text in (txn.counterparty, txn.description)
            if text
        ]
        for rule in rules:
            keyword = rule.keyword.lower()
            if any(keyword in haystack for haystack in haystacks):
                txn.category_id = rule.category_id
                categorized += 1
                break

    db.commit()
    return categorized


def main() -> None:
    db = SessionLocal()
    try:
        # Step 1: Extract unique merchants
        print("Extracting unique merchants...")
        merchant_groups = get_unique_merchants(db)
        # Use the first original variant as the representative for LLM
        merchants_for_llm = [variants[0] for variants in merchant_groups.values()]
        transaction_count = db.query(Transaction).count()
        print(f"  {len(merchants_for_llm)} unique merchants (from {transaction_count} txns)\n")

        # Step 2: Batch LLM categorization
        llm_results = batch_categorize_llm(merchants_for_llm)
        print(f"\n  LLM categorized: {len(llm_results)} merchants")
        print(f"  Categories found: {len(set(llm_results.values()))}\n")

        # Step 3: Create categories and rules
        print("Creating categories and rules...")
        cats, rules = create_categories_and_rules(db, llm_results, merchant_groups)
        print(f"  Categories created: {cats}")
        print(f"  Rules created: {rules}\n")

        # Step 4: Apply to transactions
        print("Applying categories to transactions...")
        categorized = apply_categories(db)
        total = db.query(Transaction).count()
        uncategorized = db.query(Transaction).filter(Transaction.category_id.is_(None)).count()
        print(f"  Categorized: {categorized}/{total}")
        print(f"  Still uncategorized: {uncategorized}\n")

        # Summary
        print("Category breakdown:")
        from sqlalchemy import func
        results = (
            db.query(Category.name, func.count(Transaction.id))
            .join(Transaction, Transaction.category_id == Category.id)
            .group_by(Category.name)
            .order_by(func.count(Transaction.id).desc())
            .all()
        )
        for name, count in results:
            print(f"  {name:25s}: {count}")

    finally:
        db.close()


if __name__ == "__main__":
    main()
