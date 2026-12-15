# expense-tracker

Import bank CSV statements and exported SMS alerts into a local SQLite database with editable keyword rules, CLI summaries, and offline HTML reports.

> **100% Local & Private:** All parsing, storage (`expenses.sqlite`), and HTML report generation happen strictly on your own machine using the Python standard library. Nothing is ever uploaded or sent over the network.

## Features

- Imports bank CSV exports (signed `amount` or `debit`/`credit` columns) and exported bank SMS text (`Rs.`, `INR`, `₹`).
- Automatic deduplication via transaction fingerprints so re-importing overlapping statements never creates duplicates.
- Editable JSON keyword rules (`examples/rules.json`) for categorizing spending.
- Monthly terminal summary table (`summary`) and self-contained offline HTML report (`report`).
- Zero third-party runtime dependencies (Python 3.11+ stdlib + `sqlite3`).

![expense-tracker demo](docs/demo.svg)

## Install

```bash
cd projects/expense-tracker
python -m venv .venv
# On Windows: .venv\Scripts\activate
# On macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

Import the included sample bank CSV and SMS text:

```bash
expense-tracker import-csv examples/bank_statement.csv --rules examples/rules.json
expense-tracker import-sms examples/bank_sms.txt --rules examples/rules.json
expense-tracker summary --month 2026-11
expense-tracker report --month 2026-11 --output nov-report.html
```

Sample output:

```text
Monthly Summary: 2026-11
------------------------------------------
Income:     65500.00
Expenses:    6165.50
Net:        59334.50

Expenses by Category
Category                   Amount   Share
------------------------------------------
Groceries                 2140.00   34.7%
Utilities                 1350.00   21.9%
Shopping                  1250.00   20.3%
Transport                  940.00   15.2%
Food & Dining              485.50    7.9%
```

After editing your categorization rules, apply them to all transactions already in the database:

```bash
expense-tracker --db expenses.sqlite recategorize --rules examples/rules.json
```

This updates categories without re-importing transactions or changing their amounts. Omit `--rules` to restore the built-in rules. The command reports how many categories changed.

## Running tests

```bash
pytest -q
```

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and commit guidelines.

### Good first issues

1. Add a `recategorize` command that re-applies an updated `rules.json` to existing SQLite rows.
2. Add `budget --limit Food=5000` warning indicators to the CLI summary table.
3. Support exporting filtered monthly transactions back out to CSV (`export-csv --month YYYY-MM`).

## Roadmap

- [ ] Multi-month trend comparison in HTML report
- [ ] Optional CSV column mapping profile via JSON
- [ ] Recurring subscription detection
