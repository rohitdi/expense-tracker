"""CLI entry point for expense-tracker."""

import argparse
from pathlib import Path
import re
import sys

from .db import ExpenseStore
from .importers import parse_bank_csv, parse_sms_file
from .reports import render_cli_table, render_html_report
from .rules import load_rules

_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="expense-tracker",
        description="Local-first personal expense tracker with CSV/SMS import and HTML reports.",
    )
    parser.add_argument("--db", default="expenses.sqlite", help="Local SQLite database path.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_csv = sub.add_parser("import-csv", help="Import transactions from a bank CSV file.")
    p_csv.add_argument("csv_file")
    p_csv.add_argument("--rules", help="Optional custom rules.json path.")

    p_sms = sub.add_parser("import-sms", help="Import transactions from exported bank SMS text.")
    p_sms.add_argument("sms_file")
    p_sms.add_argument("--rules", help="Optional custom rules.json path.")

    p_recat = sub.add_parser("recategorize", help="Re-apply rules to all saved transactions.")
    p_recat.add_argument("--rules", help="Optional custom rules.json path; defaults to built-in rules.")

    p_sum = sub.add_parser("summary", help="Print monthly summary table in terminal.")
    p_sum.add_argument("--month", required=True, help="Target month (YYYY-MM).")

    p_rep = sub.add_parser("report", help="Write self-contained HTML monthly report.")
    p_rep.add_argument("--month", required=True, help="Target month (YYYY-MM).")
    p_rep.add_argument("--output", "-o", default="report.html", help="Output HTML path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    store = ExpenseStore(Path(args.db))

    try:
        if args.command == "recategorize":
            try:
                rules = load_rules(Path(args.rules) if args.rules else None)
            except (FileNotFoundError, ValueError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            changed = store.recategorize(rules)
            print(f"Updated {changed} transaction(s).")
            return 0

        if args.command in ("import-csv", "import-sms"):
            try:
                rules = load_rules(Path(args.rules) if args.rules else None)
                if args.command == "import-csv":
                    txs = parse_bank_csv(Path(args.csv_file), rules)
                else:
                    txs = parse_sms_file(Path(args.sms_file), rules)
            except (FileNotFoundError, ValueError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            inserted, skipped = store.insert_transactions(txs)
            print(f"Imported {inserted} transaction(s), skipped {skipped} duplicate(s).")
            return 0

        if not _MONTH_RE.match(args.month):
            print("Error: --month must be in YYYY-MM format.", file=sys.stderr)
            return 2

        summary = store.monthly_summary(args.month)
        if args.command == "summary":
            print(render_cli_table(summary))
            return 0

        if args.command == "report":
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(render_html_report(summary), encoding="utf-8")
            print(f"Wrote HTML report -> {out}")
            return 0
    finally:
        store.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
