from types import SimpleNamespace

import pytest

from backend.agency_operations import apply_invoice_action


@pytest.mark.parametrize(
    "status,action",
    [
        ("DRAFT", "REFUND"),
        ("SENT", "REFUND"),
        ("VOID", "CREDIT"),
        ("REFUNDED", "VOID"),
        ("CREDITED", "VOID"),
        ("PAID", "VOID"),
        ("CREDITED", "REFUND"),
    ],
)
def test_invalid_finance_transitions_preserve_invoice(status, action):
    invoice = SimpleNamespace(
        status=status, total_amount=100, credit_amount=0, refund_amount=0, payment_events=[], provider="local"
    )
    with pytest.raises(ValueError):
        apply_invoice_action(invoice, action, "finance-user")
    assert invoice.status == status
    assert invoice.payment_events == []


def test_paid_invoice_can_be_partially_refunded_without_losing_payment_evidence():
    invoice = SimpleNamespace(
        status="PAID",
        total_amount=100,
        credit_amount=0,
        refund_amount=0,
        payment_events=[{"action": "MARK_PAID"}],
        provider="local",
    )
    apply_invoice_action(invoice, "REFUND", "finance-user", amount=40, note="Recorded bank refund")
    assert invoice.status == "PARTIALLY_REFUNDED"
    assert invoice.refund_amount == 40
    assert invoice.payment_events[0]["action"] == "MARK_PAID"
    with pytest.raises(ValueError):
        apply_invoice_action(invoice, "REFUND", "finance-user", amount=61)
    apply_invoice_action(invoice, "REFUND", "finance-user", amount=60)
    assert invoice.status == "REFUNDED"
