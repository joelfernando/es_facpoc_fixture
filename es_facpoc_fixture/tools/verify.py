"""
Post-seed sanity checks. Read-only SQL counts — no mutations.
"""


def run(dry_run=False):
    """Return counts of seeded records for post-seed validation."""
    import frappe

    if dry_run:
        return {"action": "would-count", "queries": [
            "Item[item_code like ITM-%]",
            "Customer[customer_name like FACPOC Customer %]",
            "Quotation[docstatus=0/1]",
            "Sales Order[docstatus=1]",
            "Sales Invoice[paid/unpaid]",
        ]}

    return {
        "items": frappe.db.count("Item", {"item_code": ["like", "ITM-%"]}),
        "customers": frappe.db.count("Customer", {"customer_name": ["like", "FACPOC Customer %"]}),
        "draft_quotations": frappe.db.count("Quotation", {"docstatus": 0}),
        "submitted_quotations": frappe.db.count("Quotation", {"docstatus": 1}),
        "sales_orders": frappe.db.count("Sales Order", {"docstatus": 1}),
        "sales_invoices_paid": frappe.db.count(
            "Sales Invoice", {"docstatus": 1, "status": "Paid"}
        ),
        "sales_invoices_unpaid": frappe.db.count(
            "Sales Invoice", {"docstatus": 1, "outstanding_amount": [">", 0]}
        ),
    }
