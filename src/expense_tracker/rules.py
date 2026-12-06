"""Keyword categorization rules for expense-tracker."""

import json
from pathlib import Path

DEFAULT_RULES: dict[str, list[str]] = {
    "Food & Dining": ["swiggy", "zomato", "cafe", "coffee", "restaurant", "pizza", "bakery"],
    "Groceries": ["bigbasket", "blinkit", "zepto", "dmart", "supermarket", "grocery", "kirana"],
    "Transport": ["uber", "ola", "metro", "fuel", "petrol", "irctc", "bus", "auto"],
    "Utilities": ["bescom", "electricity", "water", "broadband", "airtel", "jio", "recharge"],
    "Shopping": ["amazon", "flipkart", "myntra", "store", "mall"],
    "Entertainment": ["netflix", "spotify", "bookmyshow", "cinema", "prime"],
    "Income": ["salary", "payroll", "refund", "cashback", "interest", "dividend"],
}


def load_rules(rules_path: Path | None) -> dict[str, list[str]]:
    """Load editable JSON keyword rules or fall back to built-in defaults."""
    if rules_path is None:
        return {k: list(v) for k, v in DEFAULT_RULES.items()}
    if not rules_path.is_file():
        raise FileNotFoundError(f"Rules file not found: {rules_path}")
    raw = json.loads(rules_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Rules JSON must be an object mapping category -> keyword list.")
    rules: dict[str, list[str]] = {}
    for cat, words in raw.items():
        if not isinstance(words, list):
            raise ValueError(f"Keywords for '{cat}' must be a JSON array.")
        rules[str(cat)] = [str(w).strip().lower() for w in words if str(w).strip()]
    return rules


def categorize(description: str, tx_type: str, rules: dict[str, list[str]]) -> str:
    """Assign a category using case-insensitive keyword substring matching."""
    low = description.lower()
    for category, keywords in rules.items():
        if any(kw in low for kw in keywords):
            return category
    return "Income" if tx_type == "credit" else "Other"
