"""
Site-marker and data-safety guards for the FAC PoC fixture.

All seed and harden operations MUST call ensure_poc_site() first.
This prevents accidental execution on shared or production sites.
"""

# The marker value that must appear in site_config.json.
POC_SITE_MARKER = "facpoc-2026-06-06"

# Synthetic naming prefixes that are acceptable to find on a PoC site.
_SYNTHETIC_PREFIXES = ("FACPOC", "ITM-", "_Test", "Administrator", "Guest")
_SYNTHETIC_GROUPS = frozenset({
    "All Customer Groups", "All Item Groups", "All Territories",
    "All Supplier Groups", "All Employee Groups",
})


def ensure_poc_site():
    """Refuse to run unless site_config.json declares the PoC marker.

    Call at the start of every seed/harden entry point.
    """
    import frappe
    marker = frappe.conf.get("facpoc_marker")
    if marker != POC_SITE_MARKER:
        raise PermissionError(
            f"This module refuses to run outside a PoC site. "
            f"Set facpoc_marker={POC_SITE_MARKER!r} in site_config.json explicitly. "
            f"Current value: {marker!r}"
        )


def refuse_if_non_synthetic_data():
    """Abort seed if non-synthetic transactional records exist.

    Checks Customers, Items, Sales Invoices, and Sales Orders. Any record
    whose name does not start with a synthetic prefix is treated as real data.
    """
    import frappe

    checks = [
        ("Customer", "name"),
        ("Item", "item_code"),
        ("Sales Invoice", "name"),
        ("Sales Order", "name"),
    ]
    for doctype, _ in checks:
        names = frappe.get_all(doctype, pluck="name", limit=1000, ignore_permissions=True)
        non_synthetic = [
            n for n in names
            if not any(n.startswith(p) for p in _SYNTHETIC_PREFIXES)
            and n not in _SYNTHETIC_GROUPS
        ]
        if non_synthetic:
            raise RuntimeError(
                f"Refusing to seed: {doctype} contains {len(non_synthetic)} "
                f"non-synthetic records (first: {non_synthetic[:3]}). "
                f"This module must only run on a clean disposable PoC site."
            )
