"""
Unit tests for tools/guards.py.

guards.py uses `import frappe` inside its functions, so tests patch
sys.modules["frappe"] with a fresh MagicMock for each test call.
"""

import sys
import os
import unittest
from unittest.mock import MagicMock

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# Provide an initial stub so guards.py can be imported.
if "frappe" not in sys.modules:
    sys.modules["frappe"] = MagicMock()

import es_facpoc_fixture.tools.guards as guards  # noqa: E402


def _with_frappe(marker_value):
    """Install a fresh frappe stub in sys.modules, return (stub, guards module)."""
    stub = MagicMock()
    stub.conf.get.return_value = marker_value
    sys.modules["frappe"] = stub
    return stub


class TestEnsurePocSite(unittest.TestCase):

    def tearDown(self):
        # Restore a neutral stub after each test.
        sys.modules["frappe"] = MagicMock()

    def test_refuses_when_marker_absent(self):
        _with_frappe(None)
        with self.assertRaises(PermissionError) as ctx:
            guards.ensure_poc_site()
        self.assertIn("facpoc_marker", str(ctx.exception))

    def test_refuses_when_marker_wrong(self):
        _with_frappe("wrong-marker-value")
        with self.assertRaises(PermissionError):
            guards.ensure_poc_site()

    def test_refuses_when_marker_empty_string(self):
        _with_frappe("")
        with self.assertRaises(PermissionError):
            guards.ensure_poc_site()

    def test_passes_when_marker_correct(self):
        _with_frappe(guards.POC_SITE_MARKER)
        guards.ensure_poc_site()  # must not raise

    def test_marker_constant_value(self):
        self.assertEqual(guards.POC_SITE_MARKER, "facpoc-2026-06-06")


class TestRefuseIfNonSyntheticData(unittest.TestCase):

    def tearDown(self):
        sys.modules["frappe"] = MagicMock()

    def _stub_get_all(self, names_list):
        """Install frappe stub whose get_all always returns names_list."""
        stub = MagicMock()
        # Cycle through names_list so all 4 doctype checks get the same list.
        from itertools import cycle
        stub.get_all.side_effect = cycle([names_list])
        sys.modules["frappe"] = stub
        return stub

    def test_refuses_on_real_customer_name(self):
        self._stub_get_all(["Joel Ferrari", "FACPOC Customer 001"])
        with self.assertRaises(RuntimeError) as ctx:
            guards.refuse_if_non_synthetic_data()
        self.assertIn("non-synthetic", str(ctx.exception))

    def test_passes_on_all_synthetic_names(self):
        self._stub_get_all(["FACPOC Customer 001", "FACPOC Customer 002"])
        guards.refuse_if_non_synthetic_data()  # must not raise

    def test_passes_on_empty_site(self):
        self._stub_get_all([])
        guards.refuse_if_non_synthetic_data()  # must not raise

    def test_passes_on_itm_prefixed_items(self):
        self._stub_get_all(["ITM-PROD-001", "ITM-SVC-002"])
        guards.refuse_if_non_synthetic_data()  # must not raise

    def test_refuses_on_non_synthetic_item(self):
        self._stub_get_all(["Laptop Stand", "ITM-PROD-001"])
        with self.assertRaises(RuntimeError):
            guards.refuse_if_non_synthetic_data()
