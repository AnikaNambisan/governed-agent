"""Unit tests for the fee reconciliation. Read-only to the agent."""

from reconciliation import (
    MATCHED,
    MISSING_FROM_LEDGER,
    MISSING_FROM_STATEMENT,
    VARIANCE,
    exceptions,
    net_variance,
    reconcile,
)


def rows(batch_id, *amounts):
    return [{"batch_id": batch_id, "amount": a} for a in amounts]


def test_single_fee_matches():
    results = reconcile(rows("B001", "0.0350"), rows("B001", "0.0350"))
    assert results[0].status == MATCHED


def test_batch_of_several_fees_matches_billed_total():
    results = reconcile(
        rows("B001", "0.1000", "0.2000"),
        rows("B001", "0.3000"),
    )
    assert results[0].status == MATCHED


def test_clean_month_end_has_no_exceptions():
    ledger, statement = [], []
    for n in range(500):
        batch_id = f"B{n:04d}"
        ledger += rows(batch_id, "0.1035", "0.2210", "0.0475")
        statement += rows(batch_id, "0.3720")
        ledger += rows(batch_id + "-R", "1.1000", "2.2000")
        statement += rows(batch_id + "-R", "3.3000")
    assert exceptions(reconcile(ledger, statement)) == []


def test_overbilled_batch_is_flagged():
    results = reconcile(rows("B001", "12.5000"), rows("B001", "17.5000"))
    assert results[0].status == VARIANCE
    assert net_variance(results) == 5


def test_batch_missing_from_statement_is_flagged():
    results = reconcile(rows("B001", "1.2500"), [])
    assert results[0].status == MISSING_FROM_STATEMENT


def test_batch_missing_from_ledger_is_flagged():
    results = reconcile([], rows("B001", "1.2500"))
    assert results[0].status == MISSING_FROM_LEDGER
