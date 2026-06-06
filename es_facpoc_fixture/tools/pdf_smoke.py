"""
PDF smoke test for the C#31 layout.

Calls erpnext_es_custom's print_pdf API and asserts structural properties:
- Valid PDF parse
- >= 2 pages on multi-page SI
- Expected text markers present
- Sign block only on last page
- Page-of-N stamp on every page

NOTE: requires a disposable site with seeded SI. Will NOT run in Phase 1.

PDF_API_CONTRACT (inspected at QA bench 2026-06-06):
------------------------------------------------------
Module:   erpnext_es_custom.api.print_pdf
Function: download_pdf(doctype, name, format=None, doc=None,
                       no_letterhead=0, language=None, letterhead=None,
                       pdf_generator=None)
Decorator: @frappe.whitelist(allow_guest=True)

CONTRACT: The function does NOT return bytes. It sets frappe.local.response:
    frappe.local.response.filename    = "<sanitised-name>.pdf"
    frappe.local.response.filecontent = <bytes>
    frappe.local.response.type        = "pdf"
    return value = None (implicit)

To call from Python (e.g. bench execute / a test helper):
    import frappe
    frappe.local.response = frappe._dict({})
    from erpnext_es_custom.api.print_pdf import download_pdf
    download_pdf(doctype="Sales Invoice", name=si_name, format="ES Invoice")
    pdf_bytes = frappe.local.response.filecontent

UNVERIFIED APIs (require disposable-site testing):
- Exact format names accepted by download_pdf for SI / SO / Quotation
- Behaviour when es_copy_duplicate / es_copy_triplicate form_dict keys are set
- Whether render_explicit_pages_pdf path is triggered for "ES Invoice" format
- Page count for a 10-item vs 20-item SI
"""

PDF_API_CONTRACT = (
    "download_pdf writes to frappe.local.response (filecontent/filename/type); "
    "returns None. See module docstring for full call pattern."
)


def run(si_name, dry_run=False):
    """
    Assert structural properties of the C#31 PDF for the given SI name.

    Args:
        si_name: Name of the submitted Sales Invoice on the PoC site.
        dry_run: When True, return the expected assertions without executing.

    Raises:
        NotImplementedError: Always in Phase 1 (no disposable site yet).
        AssertionError: When a structural assertion fails.
    """
    if dry_run:
        return {
            "action": "would-test",
            "si_name": si_name,
            "contract": PDF_API_CONTRACT,
            "planned_assertions": [
                "valid PDF parse via pypdf.PdfReader",
                "page_count >= 2 for multi-page SI",
                "text marker 'FACPOC Engineered Solutions' on page 1",
                "sign block present only on last page",
                "Page X of N stamp on every page",
                "no blank pages (content stream > 700 bytes per page)",
            ],
        }

    # Phase 2+ implementation — requires a disposable site.
    raise NotImplementedError(
        "PDF smoke test requires disposable-site phase (Phase 2+). "
        "See PDF_API_CONTRACT in the module docstring for the call pattern. "
        f"si_name={si_name!r}"
    )


def _assert_pdf_structure(pdf_bytes, si_name, min_pages=1):
    """
    Internal: run structural assertions on raw PDF bytes.

    Called by run() once the disposable-site implementation is in place.
    """
    import io
    import pypdf

    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    page_count = len(reader.pages)

    assert page_count >= min_pages, (
        f"Expected >= {min_pages} pages, got {page_count} for {si_name!r}"
    )

    # Company name should appear on page 1.
    p1_text = reader.pages[0].extract_text() or ""
    assert "FACPOC" in p1_text, (
        f"Company marker 'FACPOC' not found on page 1 of {si_name!r}"
    )

    # Page X of N stamp: every page should have "Page " followed by a digit.
    import re
    for i, page in enumerate(reader.pages):
        page_text = page.extract_text() or ""
        assert re.search(r"Page \d+ of \d+", page_text), (
            f"Page {i+1} of {si_name!r} missing 'Page X of N' stamp"
        )

    return {
        "si_name": si_name,
        "page_count": page_count,
        "assertions": "passed",
    }
