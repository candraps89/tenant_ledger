import re
from datetime import UTC, date, datetime
from decimal import Decimal

from .repositories import accounts, audit, transactions

# Decimal places per currency determine how display amounts map to minor units.
PRECISION = {"USD": 2, "EUR": 2, "GBP": 2, "IDR": 2, "JPY": 0}
TYPES = {"DEPOSIT", "FEE", "WITHDRAWAL", "TRANSFER_IN", "TRANSFER_OUT"}

# The workbook supplies these six fields. The upload supplies one source for all rows.
FIELDS = (
    "external_id",
    "client_ref",
    "transaction_type",
    "amount",
    "currency",
    "effective_date",
)


def today():
    # Use one UTC calendar boundary for future-date checks and reversals.
    return datetime.now(UTC).date()


def money(value, currency):
    # Shift the decimal point back from minor units and preserve trailing zeros in API
    # responses.
    return format(Decimal(value).scaleb(-PRECISION[currency]), "f")


class Invalid(ValueError):
    # Expose a stable error code for API clients and readable text for import results.
    def __init__(self, code):
        self.code = code
        super().__init__(code.replace("_", " ").capitalize())


def normalize(row):
    # Treat blank spreadsheet cells and whitespace-only strings as missing fields.
    if any(row.get(k) is None or not str(row[k]).strip() for k in FIELDS):
        raise Invalid("MISSING_FIELD")
    # Text IDs preserve leading zeros that numeric spreadsheet cells can lose.
    external = row["external_id"]
    if not isinstance(external, str) or len(external.strip()) > 128:
        raise Invalid("INVALID_EXTERNAL_ID")
    # Normalize category and currency case before comparing retries. References and
    # external IDs remain case-sensitive.
    kind = str(row["transaction_type"]).strip().upper()
    if kind not in TYPES:
        raise Invalid("INVALID_TRANSACTION_TYPE")
    currency = str(row["currency"]).strip().upper()
    if currency not in PRECISION:
        raise Invalid("INVALID_CURRENCY")
    # Excel numeric cells can lose precision after 15 significant digits.
    # Large amounts must be supplied as text to preserve the minor units.
    raw = str(row["amount"]).strip()
    if (
        isinstance(row["amount"], (int, float))
        and len(raw.replace(".", "").lstrip("0")) > 15
    ):
        raise Invalid("USE_TEXT_FOR_LARGE_AMOUNT")
    # Allow unsigned decimal notation only. The movement type determines direction.
    if not re.fullmatch(r"[0-9]{1,19}(?:\.[0-9]{1,20})?", raw):
        raise Invalid("INVALID_AMOUNT")
    # Check the number of fractional digits before conversion to avoid silently rounding
    # money.
    amount = Decimal(raw)
    if -amount.as_tuple().exponent > PRECISION[currency]:
        raise Invalid("INVALID_PRECISION")
    # Scale into integer minor units and enforce SQLite's storage limit. Historical
    # movements may leave a negative balance, but each amount must be positive.
    minor = int(amount.scaleb(PRECISION[currency]))
    if not 0 < minor <= 2**63 - 1:
        raise Invalid("INVALID_AMOUNT")
    # Excel can return a datetime for a date cell. Ledger entries use calendar dates.
    day = row["effective_date"]
    if isinstance(day, datetime):
        day = day.date()
    # Round-trip the parsed date to enforce YYYY-MM-DD even when Python accepts other
    # ISO forms.
    try:
        parsed = date.fromisoformat(str(day))
        if parsed.isoformat() != str(day):
            raise ValueError
    except ValueError:
        raise Invalid("INVALID_DATE")
    # Only completed movements belong in this ledger.
    if parsed > today():
        raise Invalid("FUTURE_DATE")
    # Build one canonical representation for both spreadsheet and API submissions.
    return {
        "external_id": external.strip(),
        "client_ref": str(row["client_ref"]).strip(),
        "transaction_type": kind,
        "currency": currency,
        "amount_minor": minor,
        "effective_date": parsed.isoformat(),
    }


def public(row):
    # Copy the stored row before replacing the internal integer with a display amount.
    result = dict(row)
    result["amount"] = money(result.pop("amount_minor"), result["currency"])
    return result


# store the movement and its audit event in one transaction. The caller holds the write
def record(db, user, source, row, import_row=None):
    # Both callers hold the write transaction throughout validation, lookup and insert.
    data = normalize(row)
    firm = user["firm_id"]
    # Convert a missing client into a row-level error so one typo cannot cancel a file.
    client = accounts.find_client(db, firm, data["client_ref"])
    if client is None:
        raise Invalid("CLIENT_NOT_FOUND")
    # SQLite checks the unique key during insertion. Only retries need a lookup.
    identifier = transactions.insert(
        db, firm, user["id"], client, source, data, import_row
    )
    if identifier is None:
        old = transactions.find_external(db, firm, source, data["external_id"])
        if old is None:
            raise RuntimeError(
                "Conflicting transaction missing within write transaction"
            )
        # Compare the normalized financial fields. A changed payload under the same ID
        # requires review.
        if client != old["client_id"] or any(
            data[k] != old[k]
            for k in ("transaction_type", "amount_minor", "currency", "effective_date")
        ):
            raise Invalid("DUPLICATE_CONFLICT")
        # Return the original ID for an exact retry without creating another entry.
        return {"id": old["id"], "status": "DUPLICATE"}

    # Store the actor and readable amounts in the audit event before the caller commits.
    audit.append(
        db,
        user,
        "TRANSACTION_CREATED",
        "TRANSACTION",
        identifier,
        dict(public(data), source=source, import_row_id=import_row),
    )
    return {"id": identifier, "status": "ACCEPTED"}
