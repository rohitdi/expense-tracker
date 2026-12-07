"""Tests for expense-tracker."""

from pathlib import Path

from expense_tracker.cli import main
from expense_tracker.db import ExpenseStore
from expense_tracker.importers import parse_bank_csv, parse_sms_file
from expense_tracker.reports import render_cli_table, render_html_report
from expense_tracker.rules import DEFAULT_RULES, categorize, load_rules


def test_csv_import_and_deduplication(tmp_path: Path):
    csv_path = tmp_path / "stmt.csv"
    csv_path.write_text(
        "date,description,debit,credit\n"
        "01/11/2026,Monthly Salary,,50000\n"
        "02/11/2026,Swiggy Lunch,450.50,\n",
        encoding="utf-8",
    )
    txs = parse_bank_csv(csv_path, DEFAULT_RULES)
    assert len(txs) == 2
    assert txs[0].tx_type == "credit"
    assert txs[0].category == "Income"
    assert txs[1].date == "2026-11-02"
    assert txs[1].category == "Food & Dining"

    store = ExpenseStore(tmp_path / "exp.sqlite")
    try:
        ins1, skip1 = store.insert_transactions(txs)
        ins2, skip2 = store.insert_transactions(txs)
        assert (ins1, skip1) == (2, 0)
        assert (ins2, skip2) == (0, 2)
    finally:
        store.close()


def test_sms_parser_extracts_currency_and_direction(tmp_path: Path):
    sms_path = tmp_path / "sms.txt"
    sms_path.write_text(
        "A/c debited by Rs. 1,200.50 at BigBasket Mart on 2026-11-08.\n"
        "INR 300.00 credited from Refund Dept on 2026-11-09.\n",
        encoding="utf-8",
    )
    txs = parse_sms_file(sms_path, DEFAULT_RULES)
    assert len(txs) == 2
    assert txs[0].amount == 1200.50
    assert txs[0].tx_type == "debit"
    assert txs[0].category == "Groceries"
    assert txs[1].tx_type == "credit"
    assert txs[1].category == "Income"


def test_custom_rules_override(tmp_path: Path):
    rules_path = tmp_path / "rules.json"
    rules_path.write_text('{"Pets": ["vet", "petshop"]}', encoding="utf-8")
    rules = load_rules(rules_path)
    assert categorize("City Vet Clinic", "debit", rules) == "Pets"
    assert categorize("Unknown Shop", "debit", rules) == "Other"


def test_monthly_summary_cli_table_and_html_xss_escape(tmp_path: Path):
    store = ExpenseStore(tmp_path / "exp.sqlite")
    csv_path = tmp_path / "tx.csv"
    csv_path.write_text(
        "date,description,amount\n"
        "2026-11-01,Salary,10000\n"
        "2026-11-04,<script>alert(1)</script> Uber,-500\n",
        encoding="utf-8",
    )
    txs = parse_bank_csv(csv_path, DEFAULT_RULES)
    store.insert_transactions(txs)
    summary = store.monthly_summary("2026-11")
    store.close()

    assert summary["income"] == 10000.0
    assert summary["expense"] == 500.0
    assert summary["net"] == 9500.0

    table = render_cli_table(summary)
    assert "Transport" in table
    assert "500.00" in table

    html_out = render_html_report(summary)
    assert "<script>alert(1)</script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out


def test_cli_end_to_end_with_examples(tmp_path: Path, capsys):
    db = tmp_path / "local.sqlite"
    ex_dir = Path(__file__).resolve().parent.parent / "examples"
    html_file = tmp_path / "nov.html"

    assert main(["--db", str(db), "import-csv", str(ex_dir / "bank_statement.csv"), "--rules", str(ex_dir / "rules.json")]) == 0
    assert main(["--db", str(db), "import-sms", str(ex_dir / "bank_sms.txt"), "--rules", str(ex_dir / "rules.json")]) == 0
    assert main(["--db", str(db), "summary", "--month", "2026-11"]) == 0
    out = capsys.readouterr().out
    assert "65500.00" in out
    assert main(["--db", str(db), "report", "--month", "2026-11", "--output", str(html_file)]) == 0
    assert html_file.is_file()
    assert "Expense Report: 2026-11" in html_file.read_text(encoding="utf-8")


def test_recategorize_existing_rows_without_reimport(tmp_path: Path, capsys):
    import json
    import sqlite3

    db = tmp_path / "saved.sqlite"
    csv_path = tmp_path / "statement.csv"
    csv_path.write_text(
        "date,description,amount\n"
        "2026-10-01,City Vet Clinic,-120\n"
        "2026-11-02,Monthly Salary,1000\n"
        "2026-11-03,Unknown Shop,-10\n"
    )
    assert main(["--db", str(db), "import-csv", str(csv_path)]) == 0
    with sqlite3.connect(db) as conn:
        before = conn.execute("SELECT * FROM transactions ORDER BY id").fetchall()
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"Pets": ["VET"], "Pay": ["salary"]}))

    capsys.readouterr()
    assert main(["--db", str(db), "recategorize", "--rules", str(rules)]) == 0
    assert "Updated 2 transaction(s)." in capsys.readouterr().out
    with sqlite3.connect(db) as conn:
        after = conn.execute("SELECT * FROM transactions ORDER BY id").fetchall()
    assert [row[6] for row in after] == ["Pets", "Pay", "Other"]
    assert [row[:6] + row[7:] for row in after] == [row[:6] + row[7:] for row in before]
    assert main(["--db", str(db), "recategorize", "--rules", str(rules)]) == 0
    assert "Updated 0 transaction(s)." in capsys.readouterr().out
    assert main(["--db", str(db), "summary", "--month", "2026-10"]) == 0
    assert "Pets" in capsys.readouterr().out
    assert main(["--db", str(db), "import-csv", str(csv_path)]) == 0
    assert "skipped 3 duplicate(s)" in capsys.readouterr().out

    # Omitting --rules re-applies the same defaults as import.
    assert main(["--db", str(db), "recategorize"]) == 0
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT category FROM transactions ORDER BY id").fetchall() == [
            ("Other",), ("Income",), ("Other",)
        ]


def test_recategorize_empty_database(tmp_path: Path, capsys):
    assert main(["--db", str(tmp_path / "empty.sqlite"), "recategorize"]) == 0
    assert "Updated 0 transaction(s)." in capsys.readouterr().out


def test_recategorize_invalid_rules_leave_categories_unchanged(tmp_path: Path, capsys):
    import sqlite3

    db = tmp_path / "saved.sqlite"
    csv_path = tmp_path / "statement.csv"
    csv_path.write_text("date,description,amount\n2026-11-02,Salary,1000\n")
    assert main(["--db", str(db), "import-csv", str(csv_path)]) == 0
    rules = tmp_path / "rules.json"
    for content in ['{', '[]', '{"Bad": "not a list"}', None]:
        if content is not None:
            rules.write_text(content)
        elif rules.exists():
            rules.unlink()
        assert main(["--db", str(db), "recategorize", "--rules", str(rules)]) == 2
        assert "Error:" in capsys.readouterr().err
        with sqlite3.connect(db) as conn:
            assert conn.execute("SELECT category FROM transactions").fetchall() == [("Income",)]
