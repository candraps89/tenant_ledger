from openpyxl import Workbook

from app.ledger import FIELDS


def sample():
    # Use the same worksheet name and column definitions as the upload endpoint.
    book = Workbook()
    sheet = book.active
    sheet.title = "Transactions"
    sheet.append(FIELDS)
    # Exercise all five movement types, then include a negative amount and an unknown
    # currency for row-level rejection.
    for n, (kind, value, currency) in enumerate(
        [
            ("DEPOSIT", 1000, "USD"),
            ("WITHDRAWAL", 200, "USD"),
            ("FEE", 10, "USD"),
            ("TRANSFER_IN", 500, "USD"),
            ("TRANSFER_OUT", 100, "USD"),
            ("DEPOSIT", -500, "USD"),
            ("FEE", 20, "XYZ"),
        ],
        1,
    ):
        sheet.append(
            [
                f"TXN-{n:03}",
                "CLIENT-001" if n <= 5 else "CLIENT-002",
                kind,
                value,
                currency,
                f"2026-01-{n:02}",
            ]
        )
    # Repeat the first movement exactly to demonstrate duplicate detection.
    sheet.append([c.value for c in sheet[2]])
    # Keep the headers visible and allow room for the longer movement names.
    sheet.freeze_panes = "A2"
    for col in "ABCDEF":
        sheet.column_dimensions[col].width = 22
    return book


if __name__ == "__main__":
    # Regenerate the workbook used by both the demo and integration tests.
    sample().save("samples/transactions.xlsx")
