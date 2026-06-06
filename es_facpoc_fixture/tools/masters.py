"""
Item groups, items, customer groups, territories, and customers.
All records are idempotent: _create_if_missing skips existing records.
No hardcoded account names — resolve_default_accounts() is used where needed.
"""

from .accounting import COMPANY_NAME, resolve_default_accounts

# ─── Item definitions ─────────────────────────────────────────────────────────
# 5 stock products + 3 services; all FACPOC-prefixed, no real data.
ITEMS = [
    {"item_code": "ITM-PROD-001", "item_name": "FACPOC Widget A",
     "item_group": "Products",  "is_stock_item": 1, "stock_uom": "Nos", "standard_rate": 1000},
    {"item_code": "ITM-PROD-002", "item_name": "FACPOC Widget B",
     "item_group": "Products",  "is_stock_item": 1, "stock_uom": "Nos", "standard_rate": 2500},
    {"item_code": "ITM-PROD-003", "item_name": "FACPOC Widget C",
     "item_group": "Products",  "is_stock_item": 1, "stock_uom": "Nos", "standard_rate": 500},
    {"item_code": "ITM-PROD-004", "item_name": "FACPOC Widget D",
     "item_group": "Products",  "is_stock_item": 1, "stock_uom": "Kg",  "standard_rate": 750},
    {"item_code": "ITM-PROD-005", "item_name": "FACPOC Widget E",
     "item_group": "Products",  "is_stock_item": 1, "stock_uom": "Mtr", "standard_rate": 1500},
    {"item_code": "ITM-SVC-001", "item_name": "FACPOC Installation Service",
     "item_group": "Services",  "is_stock_item": 0, "stock_uom": "Hr",  "standard_rate": 800},
    {"item_code": "ITM-SVC-002", "item_name": "FACPOC AMC",
     "item_group": "Services",  "is_stock_item": 0, "stock_uom": "Nos", "standard_rate": 12000},
    {"item_code": "ITM-SVC-003", "item_name": "FACPOC Consultation",
     "item_group": "Services",  "is_stock_item": 0, "stock_uom": "Hr",  "standard_rate": 2000},
]

# ─── Customer definitions ──────────────────────────────────────────────────────
# 10 unregistered customers (blank GSTIN) — safe for India Compliance.
# Customers 1-7 are Direct; 8-10 are Reseller.
CUSTOMERS = [
    {
        "customer_name": f"FACPOC Customer {i:03d}",
        "customer_group": "Commercial",
        "territory": "India",
        "customer_type": "Company",
    }
    for i in range(1, 11)
]


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _company():
    import frappe
    return frappe.db.get_value("Company", {"company_name": COMPANY_NAME}, "name")


def _create_if_missing(doctype, filters, payload, dry_run=False):
    """Create a record only when it doesn't already exist.

    Returns a (action, name) tuple:
      ('skip', existing_name)       — record already present
      ('would-create', key_value)   — dry_run=True, no write
      ('created', new_name)         — record inserted
    """
    import frappe

    existing = frappe.db.get_value(doctype, filters, "name")
    if existing:
        return ("skip", existing)
    key = payload.get("name") or payload.get(list(filters.keys())[0])
    if dry_run:
        return ("would-create", key)
    doc = frappe.get_doc({"doctype": doctype, **payload})
    doc.insert(ignore_permissions=True)
    return ("created", doc.name)


# ─── Main entry ──────────────────────────────────────────────────────────────

def run(dry_run=False):
    """Create all master records. Idempotent."""
    import frappe

    company = _company()
    if not company:
        raise RuntimeError(
            "masters.run called before accounting.run — no Company exists."
        )

    results = {
        "items": [],
        "customers": [],
    }

    # Items
    for item in ITEMS:
        action, name = _create_if_missing(
            "Item", {"item_code": item["item_code"]}, item, dry_run
        )
        results["items"].append({"action": action, "name": name})

    # Customers
    for cust in CUSTOMERS:
        action, name = _create_if_missing(
            "Customer", {"customer_name": cust["customer_name"]}, cust, dry_run
        )
        results["customers"].append({"action": action, "name": name})

    return results
