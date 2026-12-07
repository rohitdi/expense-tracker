"""Local SQLite storage for expense-tracker."""

from pathlib import Path
import sqlite3

from .importers import Transaction
from .rules import categorize


class ExpenseStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                description TEXT NOT NULL,
                amount REAL NOT NULL,
                tx_type TEXT NOT NULL,
                source TEXT NOT NULL,
                category TEXT NOT NULL,
                fingerprint TEXT NOT NULL UNIQUE
            )
            """
        )
        self.conn.commit()

    def insert_transactions(self, txs: list[Transaction]) -> tuple[int, int]:
        """Insert transactions, skipping duplicates by fingerprint. Returns `(inserted, skipped)`."""
        inserted = 0
        skipped = 0
        for tx in txs:
            cur = self.conn.execute(
                """
                INSERT OR IGNORE INTO transactions
                (date, description, amount, tx_type, source, category, fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (tx.date, tx.description, tx.amount, tx.tx_type, tx.source, tx.category, tx.fingerprint),
            )
            if cur.rowcount:
                inserted += 1
            else:
                skipped += 1
        self.conn.commit()
        return inserted, skipped

    def recategorize(self, rules: dict[str, list[str]]) -> int:
        """Re-apply categorization rules to saved rows, returning the changed count."""
        rows = self.conn.execute(
            "SELECT id, description, tx_type, category FROM transactions"
        ).fetchall()
        updates = []
        for row in rows:
            category = categorize(row["description"], row["tx_type"], rules)
            if category != row["category"]:
                updates.append((category, row["id"]))
        with self.conn:
            self.conn.executemany("UPDATE transactions SET category = ? WHERE id = ?", updates)
        return len(updates)

    def monthly_summary(self, month: str) -> dict:
        """Compute income, expense, net, category totals, and rows for YYYY-MM."""
        rows = [
            dict(r)
            for r in self.conn.execute(
                "SELECT date, description, amount, tx_type, source, category "
                "FROM transactions WHERE substr(date, 1, 7) = ? ORDER BY date, id",
                (month,),
            ).fetchall()
        ]
        total_income = round(sum(r["amount"] for r in rows if r["tx_type"] == "credit"), 2)
        total_expense = round(sum(r["amount"] for r in rows if r["tx_type"] == "debit"), 2)

        by_category: dict[str, float] = {}
        for r in rows:
            if r["tx_type"] == "debit":
                by_category[r["category"]] = round(by_category.get(r["category"], 0.0) + r["amount"], 2)

        sorted_cats = sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)
        return {
            "month": month,
            "income": total_income,
            "expense": total_expense,
            "net": round(total_income - total_expense, 2),
            "categories": sorted_cats,
            "transactions": rows,
        }
