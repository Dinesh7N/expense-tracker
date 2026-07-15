"""Remap LLM-generated categories to a configurable hierarchy."""

from app.database import SessionLocal
from app.models.category import Category, CategoryRule
from app.models.transaction import Transaction

# Mapping: old_name -> (new_parent, new_name) or just new_name if top-level
REMAP = {
    # Direct renames (top-level)
    "Food & Dining": "Food",
    "EMI & Loans": "Loan",
    "Education": "Self-development",
    "Kids & Baby": "Children",
    "Transport": "Transportation",
    "Entertainment": "Social Life",
    "Travel": "Social Life",  # merge into Social Life

    # Merge into parent
    "Groceries": ("Household", "Groceries"),  # becomes subcategory of Household
    "Utilities": ("Household", "Utilities"),  # becomes subcategory of Household
    "Beauty & Wellness": ("Shopping", "Beauty"),  # becomes subcategory of Shopping
    "Insurance": ("Health", "Insurance"),  # becomes subcategory of Health
    "Health & Medical": "Health",

    # Keep as-is
    "Transfers": None,
    "Shopping": None,
    "Fuel": None,
    "Household": None,
    "Salary & Income": None,
    "ATM": None,
    "Bank Charges": None,
    "Other": None,
    "Fitness": None,
}


def main() -> None:
    db = SessionLocal()
    try:
        existing = {c.name: c for c in db.query(Category).all()}
        print(f"Existing categories: {len(existing)}\n")

        # Phase 1: Create parent categories that don't exist yet
        for old_name, target in REMAP.items():
            if isinstance(target, tuple):
                parent_name, _ = target
                if parent_name not in existing:
                    cat = Category(name=parent_name)
                    db.add(cat)
                    db.flush()
                    existing[parent_name] = cat
                    print(f"  Created parent: {parent_name}")

        # Also ensure these exist
        for name in (
            "Food",
            "Health",
            "Social Life",
            "Self-development",
            "Children",
            "Transportation",
            "Loan",
            "Fitness",
            "Gift",
        ):
            if name not in existing:
                cat = Category(name=name)
                db.add(cat)
                db.flush()
                existing[name] = cat
                print(f"  Created: {name}")

        db.flush()

        # Phase 2: Remap
        for old_name, target in REMAP.items():
            if old_name not in existing:
                continue

            old_cat = existing[old_name]

            if target is None:
                # Keep as-is
                print(f"  Keep: {old_name}")
                continue

            if isinstance(target, tuple):
                # Move as subcategory
                parent_name, new_name = target
                parent = existing[parent_name]

                if old_name == new_name:
                    # Just set parent
                    old_cat.parent_id = parent.id
                    print(f"  Nest: {old_name} -> under {parent_name}")
                else:
                    # Rename and nest
                    old_cat.name = new_name
                    old_cat.parent_id = parent.id
                    existing[new_name] = old_cat
                    print(f"  Rename+nest: {old_name} -> {parent_name}/{new_name}")
            else:
                # Simple rename or merge
                new_name = target
                if new_name in existing and existing[new_name].id != old_cat.id:
                    # Merge: move all transactions and rules to target
                    target_cat = existing[new_name]
                    txn_count = (
                        db.query(Transaction)
                        .filter(Transaction.category_id == old_cat.id)
                        .update(
                            {Transaction.category_id: target_cat.id},
                            synchronize_session="fetch",
                        )
                    )
                    rule_count = (
                        db.query(CategoryRule)
                        .filter(CategoryRule.category_id == old_cat.id)
                        .update(
                            {CategoryRule.category_id: target_cat.id},
                            synchronize_session="fetch",
                        )
                    )
                    db.delete(old_cat)
                    print(
                        f"  Merge: {old_name} -> {new_name} "
                        f"({txn_count} txns, {rule_count} rules)"
                    )
                else:
                    # Just rename
                    old_cat.name = new_name
                    existing[new_name] = old_cat
                    print(f"  Rename: {old_name} -> {new_name}")

        db.commit()

        # Summary
        print("\n--- Final category tree ---")
        top_level = (
            db.query(Category).filter(Category.parent_id.is_(None)).order_by(Category.name).all()
        )
        for cat in top_level:
            txn_count = db.query(Transaction).filter(Transaction.category_id == cat.id).count()
            child_txns = sum(
                db.query(Transaction).filter(Transaction.category_id == c.id).count()
                for c in cat.children
            )
            total = txn_count + child_txns
            children_str = ""
            if cat.children:
                children_str = " [" + ", ".join(c.name for c in cat.children) + "]"
            print(f"  {cat.name}: {total} txns{children_str}")

    finally:
        db.close()


if __name__ == "__main__":
    main()
