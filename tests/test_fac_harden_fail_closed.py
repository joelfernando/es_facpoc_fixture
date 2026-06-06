"""
Unit tests for fac_harden.run fail-closed behaviour.

Strategy: patch sys.modules entries for frappe and all FAC sub-modules
before importing fac_harden, and use fresh mock objects per test by
monkeypatching the module-level attributes directly on the MagicMock.
"""

import sys
import os
import unittest
from unittest.mock import MagicMock, patch

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# ── Install stub modules BEFORE importing fac_harden ─────────────────────────
_FRAPPE_STUB = MagicMock()
_FRAPPE_STUB.get_installed_apps.return_value = ["frappe_assistant_core"]
_FRAPPE_STUB.get_attr.return_value = "2.4.3"

_FAC_ADMIN_STUB  = MagicMock()
_FAC_HANDLER_STUB = MagicMock()

_MODULE_STUBS = {
    "frappe": _FRAPPE_STUB,
    "frappe_assistant_core": MagicMock(__version__="2.4.3"),
    "frappe_assistant_core.api": MagicMock(),
    "frappe_assistant_core.api.admin": MagicMock(),
    "frappe_assistant_core.api.admin.tools": _FAC_ADMIN_STUB,
    "frappe_assistant_core.api.handlers": MagicMock(),
    "frappe_assistant_core.api.handlers.tools": _FAC_HANDLER_STUB,
    "frappe_assistant_core.utils": MagicMock(),
    "frappe_assistant_core.utils.cache": MagicMock(),
    "frappe_assistant_core.plugins": MagicMock(),
    "frappe_assistant_core.plugins.core": MagicMock(),
    "frappe_assistant_core.plugins.core.tools": MagicMock(),
    "frappe_assistant_core.plugins.core.tools.list_documents": MagicMock(),
}

for _k, _v in _MODULE_STUBS.items():
    sys.modules.setdefault(_k, _v)

import es_facpoc_fixture.tools.fac_harden as fac_harden  # noqa: E402

_ALL_TOOLS = list(fac_harden.TOOLS_TO_DISABLE)


def _make_config(enabled_set):
    return [
        {"tool_name": t, "enabled": (1 if t in enabled_set else 0)}
        for t in _ALL_TOOLS
    ]


def _make_mcp(visible_tools):
    return {"result": {"tools": [{"name": t} for t in visible_tools]}}


class TestFacHardenFailClosed(unittest.TestCase):
    """Tests for fac_harden.run fail-closed behaviour."""

    def setUp(self):
        # Reset stubs before each test.
        _FRAPPE_STUB.reset_mock(side_effect=True, return_value=True)
        _FRAPPE_STUB.get_installed_apps.return_value = ["frappe_assistant_core"]
        _FRAPPE_STUB.get_attr.return_value = "2.4.3"
        _FAC_ADMIN_STUB.reset_mock(side_effect=True, return_value=True)
        _FAC_HANDLER_STUB.reset_mock(side_effect=True, return_value=True)

    def _patch_run(self, get_configs_side_effect, toggle_side_effect=None,
                   mcp_visible=None):
        """
        Context manager: patch the three FAC callables that fac_harden.run uses.
        These are imported inside run() via `from ... import ...`, so we must
        patch the attribute on the already-installed sys.modules stub.
        """
        _FAC_ADMIN_STUB.get_tool_configurations.side_effect = get_configs_side_effect
        _FAC_ADMIN_STUB.toggle_tool.side_effect = toggle_side_effect
        _FAC_ADMIN_STUB.toggle_tool.return_value = None
        _FAC_HANDLER_STUB.handle_tools_list.return_value = _make_mcp(mcp_visible or [])

    def test_raises_when_target_tool_missing_from_installation(self):
        """Absent tool in installation must trigger immediate failure."""
        partial = [{"tool_name": t, "enabled": 0} for t in _ALL_TOOLS[1:]]
        self._patch_run([partial])
        with self.assertRaises(RuntimeError) as ctx:
            fac_harden.run(dry_run=False)
        self.assertIn("not present in installation", str(ctx.exception))

    def test_raises_when_persisted_config_still_enabled(self):
        """Persisted config with enabled=1 after toggling must raise."""
        before = _make_config(set(_ALL_TOOLS))
        after  = _make_config({"run_python_code"})
        self._patch_run([before, after], mcp_visible=[])
        with self.assertRaises(RuntimeError) as ctx:
            fac_harden.run(dry_run=False)
        self.assertIn("still enabled in persisted config", str(ctx.exception))
        self.assertIn("run_python_code", str(ctx.exception))

    def test_raises_when_mcp_still_lists_disabled_tool(self):
        """MCP tools/list including a disabled tool must raise."""
        before = _make_config(set(_ALL_TOOLS))
        after  = _make_config(set())
        self._patch_run([before, after], mcp_visible=["delete_document"])
        with self.assertRaises(RuntimeError) as ctx:
            fac_harden.run(dry_run=False)
        self.assertIn("still appears in MCP tools/list", str(ctx.exception))
        self.assertIn("delete_document", str(ctx.exception))

    def test_succeeds_when_all_channels_clear(self):
        """All channels clear => return success dict."""
        before = _make_config(set(_ALL_TOOLS))
        after  = _make_config(set())
        safe = ["fetch", "search", "get_document", "get_doctype_info"]
        self._patch_run([before, after], mcp_visible=safe)
        result = fac_harden.run(dry_run=False)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["persisted_check"], "ok")
        self.assertEqual(result["mcp_check"], "ok")
        self.assertEqual(result["disabled_count"], len(_ALL_TOOLS))

    def test_dry_run_returns_would_disable_without_calling_toggle(self):
        """dry_run=True must not call toggle_tool."""
        before = _make_config(set(_ALL_TOOLS))
        self._patch_run([before])
        result = fac_harden.run(dry_run=True)
        self.assertEqual(result["action"], "would-disable")
        self.assertEqual(result["tool_count"], len(_ALL_TOOLS))
        _FAC_ADMIN_STUB.toggle_tool.assert_not_called()

    def test_raises_on_toggle_error(self):
        """toggle_tool error must propagate as RuntimeError."""
        before = _make_config(set(_ALL_TOOLS))
        after  = _make_config(set())
        self._patch_run([before, after], toggle_side_effect=Exception("DB locked"))
        with self.assertRaises(RuntimeError) as ctx:
            fac_harden.run(dry_run=False)
        self.assertIn("toggle errors", str(ctx.exception))

    def test_tools_to_disable_count(self):
        """Exactly 12 tools in the disable list."""
        self.assertEqual(len(fac_harden.TOOLS_TO_DISABLE), 12)

    def test_list_documents_in_disable_list(self):
        """list_documents must be in the disable list (PR #190 mitigation)."""
        self.assertIn("list_documents", fac_harden.TOOLS_TO_DISABLE)
