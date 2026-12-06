"""Bank CSV and exported SMS text parsers."""

import csv
from dataclasses import dataclass
from datetime import datetime
import hashlib
from pathlib import Path
import re

from .rules import categorize

_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d")
_SMS_AMOUNT_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE)
_SMS_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})\b")
_SMS_MERCHANT_RE = re.compile(r"\b(?:at|to|from|via)\s+([A-Za-z0-9][A-Za-z0-9\s&._-]{1,40}?)(?:\s+on|\s+Ref|\.|,|$)", re.IGNORECASE)


@dataclass
class Transaction:
    date: str  # YYYY-MM-DD
    description: str
    amount: float
    tx_type: str  # "debit" | "credit"
    source: str  # "csv" | "sms"
    category: str
    fingerprint: str


def normalize_date(raw: str) -> str:
    s = raw.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Unsupported date format: '{raw}'")


def _make_fingerprint(date: str, description: str, amount: float, tx_type: str) -> str:
    base = f"{date}|{description.strip().lower()}|{amount:.2f}|{tx_type}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]


def _parse_money(raw: str) -> float:
    cleaned = re.sub(r"[^\d.\-]", "", raw.replace(",", ""))
    if not cleaned:
        return 0.0
    return float(cleaned)


def parse_bank_csv(csv_path: Path, rules: dict[str, list[str]]) -> list[Transaction]:
    """Parse bank CSV with either `amount` (signed) or `debit`/`credit` columns."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    txs: list[Transaction] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV file is empty or missing headers.")
        cols = {c.strip().lower(): c for c in reader.fieldnames}

        date_col = cols.get("date") or cols.get("txn_date") or cols.get("transaction date")
        desc_col = cols.get("description") or cols.get("narration") or cols.get("merchant") or cols.get("particulars")
        if not date_col or not desc_col:
            raise ValueError("CSV must have date and description/narration columns.")

        for row in reader:
            raw_date = (row.get(date_col) or "").strip()
            desc = (row.get(desc_col) or "").strip()
            if not raw_date or not desc:
                continue
            date_iso = normalize_date(raw_date)

            tx_type = "debit"
            amount = 0.0
            if "debit" in cols or "credit" in cols:
                debit_val = _parse_money(row.get(cols.get("debit", ""), "") or "")
                credit_val = _parse_money(row.get(cols.get("credit", ""), "") or "")
                if credit_val > 0:
                    tx_type, amount = "credit", credit_val
                else:
                    tx_type, amount = "debit", abs(debit_val)
            elif "amount" in cols:
                signed = _parse_money(row.get(cols["amount"], "") or "")
                type_col = cols.get("type") or cols.get("tx_type")
                explicit_type = (row.get(type_col, "") if type_col else "").strip().lower()
                if explicit_type in ("credit", "cr"):
                    tx_type, amount = "credit", abs(signed)
                elif explicit_type in ("debit", "dr"):
                    tx_type, amount = "debit", abs(signed)
                elif signed >= 0 and explicit_type == "":
                    tx_type, amount = "credit", signed
                else:
                    tx_type, amount = "debit", abs(signed)
            else:
                raise ValueError("CSV must contain 'amount' or 'debit'/'credit' columns.")

            if amount <= 0:
                continue
            cat = categorize(desc, tx_type, rules)
            fp = _make_fingerprint(date_iso, desc, amount, tx_type)
            txs.append(Transaction(date_iso, desc, round(amount, 2), tx_type, "csv", cat, fp))
    return txs


def parse_sms_file(sms_path: Path, rules: dict[str, list[str]]) -> list[Transaction]:
    """Parse newline-separated bank alert SMS messages."""
    if not sms_path.is_file():
        raise FileNotFoundError(f"SMS file not found: {sms_path}")

    txs: list[Transaction] = []
    for line in sms_path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        amt_m = _SMS_AMOUNT_RE.search(text)
        date_m = _SMS_DATE_RE.search(text)
        if not amt_m or not date_m:
            continue

        amount = _parse_money(amt_m.group(1))
        if amount <= 0:
            continue
        date_iso = normalize_date(date_m.group(1))

        low = text.lower()
        tx_type = "credit" if any(w in low for w in ("credited", "received", "deposited", "refund")) else "debit"
        merch_m = _SMS_MERCHANT_RE.search(text)
        desc = merch_m.group(1).strip() if merch_m else text[:50]
        cat = categorize(desc + " " + text, tx_type, rules)
        fp = _make_fingerprint(date_iso, desc, amount, tx_type)
        txs.append(Transaction(date_iso, desc, round(amount, 2), tx_type, "sms", cat, fp))
    return txs
