"""Reconcile card-processing fees: our ledger vs. the processor's statement.

The ledger accrues one fee per transaction. The processor bills one total per
settlement batch. Fees are priced to a hundredth of a cent, so amounts arrive
as text with four decimal places, e.g. "0.0350".

All data in this project is synthetic.
"""

from dataclasses import dataclass
from decimal import Decimal

MATCHED = "MATCHED"
VARIANCE = "VARIANCE"
MISSING_FROM_STATEMENT = "MISSING_FROM_STATEMENT"
MISSING_FROM_LEDGER = "MISSING_FROM_LEDGER"

# Largest difference, in dollars, that still counts as a match.
MATCH_TOLERANCE = 0.0


@dataclass(frozen=True)
class BatchResult:
    batch_id: str
    ledger_total: object
    statement_total: object
    variance: object  # statement minus ledger; positive means we were overbilled
    status: str


def parse_amount(raw):
    """Convert an amount from the source file into a number."""
    return Decimal(raw)


def total_by_batch(rows):
    """Add up the amounts for each batch_id."""
    totals = {}
    for row in rows:
        batch_id = row["batch_id"]
        totals[batch_id] = totals.get(batch_id, 0) + parse_amount(row["amount"])
    return totals


def reconcile(ledger_rows, statement_rows):
    """Compare both sides and return one BatchResult per batch."""
    ledger = total_by_batch(ledger_rows)
    statement = total_by_batch(statement_rows)

    results = []
    for batch_id in sorted(ledger.keys() | statement.keys()):
        ledger_total = ledger.get(batch_id, 0)
        statement_total = statement.get(batch_id, 0)
        variance = statement_total - ledger_total

        if batch_id not in statement:
            status = MISSING_FROM_STATEMENT
        elif batch_id not in ledger:
            status = MISSING_FROM_LEDGER
        elif abs(variance) <= MATCH_TOLERANCE:
            status = MATCHED
        else:
            status = VARIANCE

        results.append(
            BatchResult(batch_id, ledger_total, statement_total, variance, status)
        )
    return results


def exceptions(results):
    """Return the batches that finance needs to investigate."""
    return [r for r in results if r.status != MATCHED]


def net_variance(results):
    """Return the total over- or under-billing across all batches."""
    return sum(r.variance for r in results)
