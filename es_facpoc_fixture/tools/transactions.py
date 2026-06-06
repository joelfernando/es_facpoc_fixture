"""
Quotation -> Sales Order -> Sales Invoice -> Payment Entry chains.

Uses ERPNext helper functions to build downstream documents so we don't
manually wire account names. resolve_default_accounts() handles any
account lookups that are needed.

Phase 1 scope: basic 1-item quotation per customer (3 customers).
Multi-page SI (Phase 5+) is deferred until a disposable site is available.
See pdf_smoke.py for the PDF assertion phase.

Idempotency: detects existing Quotations by customer + transaction_date +
currency before creating new ones.
"""

import frappe
from .accounting import COMPANY_NAME, resolve_default_accounts

# Subset of customers to use for transaction chains (first 3 of 10).
_TXN_CUSTOMERS = [f"FACPOC Customer {i:03d}" for i in range(1, 4)]

# Item used in single-item chain.
_TXN_ITEM = "ITM-PROD-001"
_TXN_DATE = "2026-04-15"
_TXN_CURRENCY = "INR"


def _company():
    return frappe.db.get_value("Company", {"company_name": COMPANY_NAME}, "name")


def _existing_quotation(customer, transaction_date):
    """Return name of an existing Quotation matching customer + date, or None."""
    return frappe.db.get_value(
        "Quotation",
        {
            "party_name": customer,
            "transaction_date": transaction_date,
            "currency": _TXN_CURRENCY,
        },
        "name",
    )


def _make_quotation(customer, company, dry_run=False):
    """Create a submitted Quotation for the given customer."""
    existing = _existing_quotation(customer, _TXN_DATE)
    if existing:
        return ("skip", existing)
    if dry_run:
        return ("would-create", f"QT for {customer}")

    qt = frappe.get_doc({
        "doctype": "Quotation",
        "quotation_to": "Customer",
        "party_name": customer,
        "transaction_date": _TXN_DATE,
        "currency": _TXN_CURRENCY,
        "company": company,
        "items": [{
            "item_code": _TXN_ITEM,
            "qty": 2,
            "rate": 1000,
        }],
    })
    qt.insert(ignore_permissions=True)
    qt.submit()
    return ("created", qt.name)


def run(dry_run=False):
    """
    Create Quotation -> SO -> SI -> Payment chains for 3 synthetic customers.

    NOTE: The SO/SI/Payment steps require ERPNext mapped-document helpers
    (make_sales_order, make_sales_invoice, get_payment_entry) which are only
    verifiable against a live Frappe site. These steps are stubs in Phase 1
    and will be completed during disposable-site testing.
    """
    company = _company()
    if not company:
        raise RuntimeError(
            "transactions.run called before accounting.run — no Company exists."
        )

    results = {"quotations": [], "sales_orders": [], "sales_invoices": [], "payments": []}

    for customer in _TXN_CUSTOMERS:
        action, qt_name = _make_quotation(customer, company, dry_run)
        results["quotations"].append({"action": action, "name": qt_name, "customer": customer})

        # SO / SI / Payment: stubs — require disposable-site verification.
        # Will be implemented in Phase 2 (disposable-site testing).
        results["sales_orders"].append({"action": "deferred", "reason": "Phase 2+", "customer": customer})
        results["sales_invoices"].append({"action": "deferred", "reason": "Phase 2+", "customer": customer})
        results["payments"].append({"action": "deferred", "reason": "Phase 2+", "customer": customer})

    return results
