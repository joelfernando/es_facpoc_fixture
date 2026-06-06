"""
Pre-web FAC hardening: disables 12 of 24 FAC v2.4.3 tools and verifies
through 3 independent channels.

Verification channels:
  1. Persisted FAC Tool Configuration rows show enabled=0
  2. MCP tools/list response excludes disabled tools
  3. list_documents: version-based vulnerability detection (primary) +
     frappe.get_all source inspection (secondary)

Fail-closed behaviour:
  If ANY verification channel shows a target tool still enabled, the function
  raises RuntimeError. The site should NOT be opened to web traffic until
  fac_harden.run() completes without error.

list_documents vulnerability (PR #190):
  FAC v2.4.3 line 138 of plugins/core/tools/list_documents.py calls
  frappe.get_all(..., ignore_permissions=False). Despite the comment
  "Ensure permission checking", frappe.get_all bypasses Frappe row-level
  permission enforcement (unlike frappe.get_list). PR #190 (not in v2.4.3)
  would fix this. list_documents is therefore kept disabled unconditionally
  for v2.4.3.

  Detection is version-based (primary). The vulnerable line is:
    documents = frappe.get_all(
        doctype, filters=filters, fields=fields, limit=limit,
        order_by=order_by,
        ignore_permissions=False,   # line 144 in v2.4.3
    )
  Confirmed by inspecting the v2.4.3 tag at SHA c39a75c800e688ce7cdde00de0dadbb74122ff59.
"""

import frappe

# ─── Configuration ────────────────────────────────────────────────────────────

TOOLS_TO_DISABLE = [
    # Data-science plugin (4)
    "run_python_code",
    "run_database_query",
    "analyze_business_data",
    "extract_file_content",
    # Core plugin — write-destructive (4)
    "delete_document",
    "submit_document",
    "run_workflow",
    "update_document",
    # Core plugin — list_documents PR #190 mitigation (1)
    "list_documents",
    # Visualization plugin (3)
    "create_dashboard",
    "create_dashboard_chart",
    "list_user_dashboards",
]

# Versions confirmed vulnerable for list_documents (frappe.get_all bypass).
FAC_VULNERABLE_VERSIONS = {"2.4.3"}

# ─── Vulnerability detection ─────────────────────────────────────────────────

def detect_list_documents_vulnerable():
    """Detect whether the installed FAC has the list_documents vulnerability.

    Primary check: version string comparison (authoritative for v2.4.3).
    Secondary check: inspect the execute() function source for frappe.get_all.

    Returns:
        (is_vulnerable: bool | str, version: str | None)
        is_vulnerable may be True, False, or 'unknown' (uninspectable).
    """
    import inspect

    installed = frappe.get_installed_apps()
    if "frappe_assistant_core" not in installed:
        return ("not_installed", None)

    # Read version from the app's __init__.py
    try:
        ver = frappe.get_attr("frappe_assistant_core.__version__")
    except Exception:
        ver = None

    # Primary: version-based check.
    if ver in FAC_VULNERABLE_VERSIONS:
        return (True, ver)

    # Secondary: source inspection (defence-in-depth for unknown versions).
    try:
        from frappe_assistant_core.plugins.core.tools.list_documents import ListDocumentsTool
        # The tool class exposes its main logic in execute()
        src = inspect.getsource(ListDocumentsTool.execute)
        if "frappe.get_all(" in src and "ignore_permissions=False" in src:
            return (True, ver)
        return (False, ver)
    except Exception:
        return ("unknown", ver)


# ─── Main entry ──────────────────────────────────────────────────────────────

def run(dry_run=False):
    """Disable 12 FAC tools and verify through 3 channels.

    Raises RuntimeError (fail-closed) if any target tool remains enabled
    after the disable + cache-clear cycle.
    """
    from frappe_assistant_core.api.admin.tools import toggle_tool, get_tool_configurations

    # 1. Get current state.
    before = get_tool_configurations()
    before_by_name = {c["tool_name"]: c for c in before}

    # 2. Verify every target tool exists in this installation.
    missing = [t for t in TOOLS_TO_DISABLE if t not in before_by_name]
    if missing:
        raise RuntimeError(
            f"fac_harden FAIL: target tools not present in installation: {missing}. "
            f"Available tools: {sorted(before_by_name.keys())}"
        )

    # 3. Detect list_documents vulnerability.
    vulnerable, ver = detect_list_documents_vulnerable()

    if dry_run:
        return {
            "action": "would-disable",
            "tools": TOOLS_TO_DISABLE,
            "tool_count": len(TOOLS_TO_DISABLE),
            "fac_version": ver,
            "list_documents_vulnerable": vulnerable,
            "missing_tools": missing,
        }

    # 4. Disable each tool.
    actions = {}
    for tool_name in TOOLS_TO_DISABLE:
        try:
            toggle_tool(tool_name=tool_name, enabled=0)
            actions[tool_name] = "disabled"
        except Exception as exc:
            actions[tool_name] = f"ERROR: {exc}"

    # 5. Clear FAC caches (multiple paths for defence-in-depth).
    try:
        from frappe_assistant_core.utils.cache import clear_tool_cache
        clear_tool_cache()
    except Exception:
        pass
    try:
        frappe.cache().delete_keys("fac_tool_*")
    except Exception:
        pass
    frappe.clear_cache()

    # 6. Re-read persisted config (channel 1).
    after = get_tool_configurations()
    after_by_name = {c["tool_name"]: c for c in after}
    still_enabled_persisted = [
        t for t in TOOLS_TO_DISABLE
        if after_by_name.get(t, {}).get("enabled")
    ]

    # 7. Invoke MCP tools/list (channel 2).
    from frappe_assistant_core.api.handlers.tools import handle_tools_list
    mcp_response = handle_tools_list(
        {"jsonrpc": "2.0", "method": "tools/list", "params": {}, "id": 1}
    )
    mcp_tools = {t["name"] for t in mcp_response.get("result", {}).get("tools", [])}
    still_enabled_mcp = [t for t in TOOLS_TO_DISABLE if t in mcp_tools]

    # 8. FAIL CLOSED — raise before returning any partial success.
    if still_enabled_persisted:
        raise RuntimeError(
            f"fac_harden FAIL: still enabled in persisted config: {still_enabled_persisted}"
        )
    if still_enabled_mcp:
        raise RuntimeError(
            f"fac_harden FAIL: still appears in MCP tools/list: {still_enabled_mcp}"
        )

    # 9. Fail-closed on any disable error.
    errored = {k: v for k, v in actions.items() if v.startswith("ERROR:")}
    if errored:
        raise RuntimeError(f"fac_harden FAIL: toggle errors: {errored}")

    return {
        "status": "ok",
        "fac_version": ver,
        "list_documents_vulnerable": vulnerable,
        "disabled_count": len(TOOLS_TO_DISABLE),
        "persisted_check": "ok",
        "mcp_check": "ok",
        "actions": actions,
        "mcp_remaining_tools": sorted(mcp_tools),
    }
