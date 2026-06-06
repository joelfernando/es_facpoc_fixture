"""
Setup wizard wrapper for the FAC PoC Company.

Uses ONLY the verified-required fields for ERPNext v16 setup_complete().
Required keys confirmed: country, fy_start_date, fy_end_date, company_name,
company_abbr, currency, chart_of_accounts, domain.
The `password` key is intentionally omitted — ERPNext v16 ignores it.
"""

COMPANY_NAME = "FACPOC Engineered Solutions Pvt Ltd"
COMPANY_ABBR = "FACPOC"

WIZARD_PAYLOAD = {
    "country": "India",
    "currency": "INR",
    "language": "English",
    "time_zone": "Asia/Kolkata",
    "company_name": COMPANY_NAME,
    "company_abbr": COMPANY_ABBR,
    "chart_of_accounts": "Standard with Numbers",
    "fy_start_date": "2026-04-01",
    "fy_end_date": "2027-03-31",
    "domain": "Distribution",
    # password intentionally omitted — ignored by ERPNext v16 setup_complete
}


def run(dry_run=False):
    """Run setup wizard if the Company does not already exist (idempotent)."""
    import frappe

    existing = frappe.db.get_value("Company", {"company_name": COMPANY_NAME}, "name")
    if existing:
        return {"action": "skip", "reason": "company already exists", "name": existing}
    if dry_run:
        return {"action": "would-run", "payload": WIZARD_PAYLOAD}

    from erpnext.setup.setup_wizard.setup_wizard import setup_complete
    setup_complete(WIZARD_PAYLOAD)
    return {"action": "created", "company": COMPANY_NAME}


def resolve_default_accounts(company):
    """Look up key accounts by account_type — never hardcode names.

    Returns a dict keyed by role (receivable, payable, cash, bank, income).
    Values may be None if the CoA template did not create that account_type;
    callers must handle None gracefully.
    """
    import frappe

    def _first(account_type, extra_filters=None):
        filters = {"company": company, "account_type": account_type, "is_group": 0}
        if extra_filters:
            filters.update(extra_filters)
        return frappe.db.get_value("Account", filters, "name")

    return {
        "receivable": _first("Receivable"),
        "payable":    _first("Payable"),
        "cash":       _first("Cash"),
        "bank":       _first("Bank"),
        "income":     _first("Income Account"),
        "stock":      _first("Stock"),
    }
