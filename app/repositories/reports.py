class ExactSum:
    """Accumulate minor units without SQLite SUM overflowing signed int64."""

    def __init__(self):
        # SQLite creates a fresh accumulator for each currency and aggregate.
        self.total = 0

    def step(self, value):
        # Python integers can hold totals larger than any single SQLite integer.
        self.total += value

    def finalize(self):
        # Return text across the SQLite boundary to keep large totals exact.
        return str(self.total)


def balances(db, firm, client, day):
    # SQLite aggregate functions are registered separately on each connection.
    db.create_aggregate("exact_sum", 1, ExactSum)
    # Include the cutoff day and group currencies separately. Late imports count by
    # effective date, even if they were recorded later.
    return db.execute(
        """SELECT currency,exact_sum(signed_amount_minor) total FROM ledger_entries
      WHERE firm_id=? AND client_id=? AND effective_date<=? GROUP BY currency ORDER BY currency""",
        (firm, client, day.isoformat()),
    ).fetchall()


def summary(db, firm, client, start, end):
    db.create_aggregate("exact_sum", 1, ExactSum)
    # Show outflows and fees as positive costs. Reversals reduce their original
    # category. Net change uses the signed movements directly.
    return db.execute(
        """SELECT currency,
      exact_sum(CASE WHEN transaction_type IN ('TRANSFER_IN','DEPOSIT') THEN signed_amount_minor ELSE 0 END) inflows,
      exact_sum(CASE WHEN transaction_type IN ('TRANSFER_OUT','WITHDRAWAL') THEN -signed_amount_minor ELSE 0 END) outflows,
      exact_sum(CASE WHEN transaction_type='FEE' THEN -signed_amount_minor ELSE 0 END) fees,
      exact_sum(signed_amount_minor) net_change FROM ledger_entries
      WHERE firm_id=? AND client_id=? AND effective_date BETWEEN ? AND ?
      GROUP BY currency ORDER BY currency""",
        (firm, client, start, end),
    ).fetchall()
