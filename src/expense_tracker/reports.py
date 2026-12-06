"""CLI table and offline self-contained HTML report renderers."""

import html


def render_cli_table(summary: dict) -> str:
    """Format a monthly summary into an aligned plain-text table."""
    lines = [
        f"Monthly Summary: {summary['month']}",
        "-" * 42,
        f"Income:   {summary['income']:>10.2f}",
        f"Expenses: {summary['expense']:>10.2f}",
        f"Net:      {summary['net']:>10.2f}",
        "",
        "Expenses by Category",
        f"{'Category':<22} {'Amount':>10} {'Share':>7}",
        "-" * 42,
    ]
    total_exp = summary["expense"] or 1.0
    if not summary["categories"]:
        lines.append("(no expenses recorded)")
    else:
        for cat, amt in summary["categories"]:
            pct = (amt / total_exp) * 100
            lines.append(f"{cat:<22} {amt:>10.2f} {pct:>6.1f}%")
    return "\n".join(lines)


def render_html_report(summary: dict) -> str:
    """Generate a self-contained offline HTML report with escaped values."""
    month = html.escape(summary["month"])
    max_cat = max((amt for _, amt in summary["categories"]), default=1.0) or 1.0

    bars_html = []
    for cat, amt in summary["categories"]:
        width = max(2, int((amt / max_cat) * 100))
        bars_html.append(
            f"<div class='bar-row'>"
            f"<span class='cat'>{html.escape(cat)}</span>"
            f"<div class='bar-wrap'><div class='bar' style='width:{width}%'></div></div>"
            f"<span class='amt'>{amt:.2f}</span>"
            f"</div>"
        )
    if not bars_html:
        bars_html.append("<p>No expenses recorded for this month.</p>")

    tx_rows = []
    for tx in summary["transactions"]:
        tx_rows.append(
            f"<tr>"
            f"<td>{html.escape(tx['date'])}</td>"
            f"<td>{html.escape(tx['description'])}</td>"
            f"<td>{html.escape(tx['category'])}</td>"
            f"<td>{html.escape(tx['tx_type'])}</td>"
            f"<td class='num'>{tx['amount']:.2f}</td>"
            f"</tr>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Expense Report - {month}</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 820px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
  .cards {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; margin: 1.5rem 0; }}
  .card {{ background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 1rem; }}
  .card small {{ color: #6b7280; display: block; }}
  .card strong {{ font-size: 1.35rem; }}
  .bar-row {{ display: flex; align-items: center; gap: 0.75rem; margin: 0.4rem 0; }}
  .cat {{ width: 150px; font-size: 0.9rem; }}
  .bar-wrap {{ flex: 1; background: #e5e7eb; height: 14px; border-radius: 7px; overflow: hidden; }}
  .bar {{ background: #16a34a; height: 100%; }}
  .amt {{ width: 80px; text-align: right; font-variant-numeric: tabular-nums; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 1.5rem; font-size: 0.9rem; }}
  th, td {{ border-bottom: 1px solid #e5e7eb; padding: 0.5rem; text-align: left; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
  <h1>Expense Report: {month}</h1>
  <p>Generated locally from SQLite (zero external requests).</p>
  <div class="cards">
    <div class="card"><small>Income</small><strong>{summary['income']:.2f}</strong></div>
    <div class="card"><small>Expenses</small><strong>{summary['expense']:.2f}</strong></div>
    <div class="card"><small>Net</small><strong>{summary['net']:.2f}</strong></div>
  </div>
  <h2>Expenses by Category</h2>
  {''.join(bars_html)}
  <h2>Transactions</h2>
  <table>
    <thead><tr><th>Date</th><th>Description</th><th>Category</th><th>Type</th><th class="num">Amount</th></tr></thead>
    <tbody>{''.join(tx_rows)}</tbody>
  </table>
</body>
</html>
"""
