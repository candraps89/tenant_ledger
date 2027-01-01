from io import BytesIO
from zipfile import ZipFile

from fastapi import HTTPException
from openpyxl import load_workbook

from .ledger import FIELDS

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000


def parse(file):
    # Read one byte beyond the limit to distinguish an exact fit from a larger upload.
    blob = file.file.read(MAX_BYTES + 1)
    if len(blob) > MAX_BYTES:
        raise HTTPException(413, "Maximum file size is 5 MiB")
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "Expected an .xlsx workbook")
    try:
        # An XLSX file is a ZIP archive. Check its declared expanded size before opening
        # the workbook.
        with ZipFile(BytesIO(blob)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 32 * 1024 * 1024:
                raise HTTPException(413, "Expanded workbook exceeds 32 MiB")
        # Stream worksheet cells and keep formulas visible so we can flag them.
        book = load_workbook(BytesIO(blob), read_only=True, keep_links=False)
        try:
            sheet = book["Transactions"]
            # Some spreadsheet exporters report incorrect dimensions. Scan the sheet and
            # inspect one extra column for unexpected data.
            sheet.reset_dimensions()
            rows = sheet.iter_rows(max_col=len(FIELDS) + 1)
            headers = [cell.value for cell in next(rows)]
            # Accept reordered columns but require each expected field exactly once.
            if headers[-1] is not None or set(headers[:-1]) != set(FIELDS):
                raise HTTPException(422, {"expected_headers": FIELDS})
            result = []
            # Start at row two so users can find rejected rows in the original workbook.
            for number, cells in enumerate(rows, 2):
                # Count physical rows, including blanks, to bound work on sparse
                # spreadsheets.
                if number > MAX_ROWS + 1:
                    raise HTTPException(413, "Maximum 5000 rows")
                # Empty lines contribute no transactions and do not affect batch totals.
                if all(c.value is None for c in cells):
                    continue
                # Mark formulas, spreadsheet errors and an unexpected adjacent value as
                # row errors. Other rows can still be imported.
                bad = (
                    any(c.data_type in ("f", "e") for c in cells)
                    or cells[-1].value is not None
                )
                # Use the actual column order when mapping cells to ledger fields.
                values = dict(zip(headers[:-1], [c.value for c in cells[:-1]]))
                result.append((number, values, bad))
            # A header alone cannot produce a meaningful import batch.
            if not result:
                raise HTTPException(422, "No transaction rows")
            return result
        finally:
            book.close()
    # Preserve specific validation errors. Give malformed files a generic response
    # without exposing parser internals.
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            422, "Invalid workbook or missing Transactions worksheet"
        ) from exc
