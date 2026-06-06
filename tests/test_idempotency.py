"""
Unit tests for _create_if_missing idempotency in tools/masters.py.

masters.py uses `import frappe` inside its functions, so tests patch
sys.modules["frappe"] per test to avoid cross-test pollution.
"""

import sys
import os
import unittest
from unittest.mock import MagicMock

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

if "frappe" not in sys.modules:
    sys.modules["frappe"] = MagicMock()

from es_facpoc_fixture.tools.masters import _create_if_missing  # noqa: E402


def _install_frappe(**kwargs):
    """Install a fresh MagicMock frappe with specified db.get_value behaviour."""
    stub = MagicMock()
    stub.db.get_value.return_value = kwargs.get("get_value_returns", None)
    if "get_doc_name" in kwargs:
        mock_doc = MagicMock()
        mock_doc.name = kwargs["get_doc_name"]
        stub.get_doc.return_value = mock_doc
    sys.modules["frappe"] = stub
    return stub


class TestCreateIfMissing(unittest.TestCase):

    def tearDown(self):
        sys.modules["frappe"] = MagicMock()

    def test_skip_when_record_exists(self):
        """Returns ('skip', existing_name) without inserting."""
        _install_frappe(get_value_returns="EXISTING-001")

        action, name = _create_if_missing(
            "Item", {"item_code": "ITM-PROD-001"}, {"item_code": "ITM-PROD-001"}
        )

        self.assertEqual(action, "skip")
        self.assertEqual(name, "EXISTING-001")

    def test_would_create_when_dry_run_and_absent(self):
        """Returns ('would-create', key) when dry_run=True and record absent."""
        stub = _install_frappe(get_value_returns=None)

        action, name = _create_if_missing(
            "Item",
            {"item_code": "ITM-PROD-001"},
            {"item_code": "ITM-PROD-001"},
            dry_run=True,
        )

        self.assertEqual(action, "would-create")
        self.assertEqual(name, "ITM-PROD-001")
        stub.get_doc.assert_not_called()

    def test_creates_when_absent_and_not_dry_run(self):
        """Inserts doc and returns ('created', new_name) when absent."""
        stub = _install_frappe(get_value_returns=None, get_doc_name="ITM-PROD-001")

        action, name = _create_if_missing(
            "Item",
            {"item_code": "ITM-PROD-001"},
            {"item_code": "ITM-PROD-001"},
            dry_run=False,
        )

        self.assertEqual(action, "created")
        self.assertEqual(name, "ITM-PROD-001")
        stub.get_doc.return_value.insert.assert_called_once_with(ignore_permissions=True)

    def test_uses_name_key_when_present_in_payload(self):
        """When payload has 'name', it is used as the key for dry_run."""
        _install_frappe(get_value_returns=None)

        action, name = _create_if_missing(
            "Customer",
            {"customer_name": "FACPOC Customer 001"},
            {"name": "FACPOC Customer 001", "customer_name": "FACPOC Customer 001"},
            dry_run=True,
        )

        self.assertEqual(action, "would-create")
        self.assertEqual(name, "FACPOC Customer 001")

    def test_second_call_skips_when_first_created(self):
        """First call creates; second call sees the record and skips."""
        # First call: absent.
        _install_frappe(get_value_returns=None, get_doc_name="ITM-SVC-001")
        action1, _ = _create_if_missing(
            "Item", {"item_code": "ITM-SVC-001"}, {"item_code": "ITM-SVC-001"}
        )
        self.assertEqual(action1, "created")

        # Second call: now exists.
        _install_frappe(get_value_returns="ITM-SVC-001")
        action2, name2 = _create_if_missing(
            "Item", {"item_code": "ITM-SVC-001"}, {"item_code": "ITM-SVC-001"}
        )
        self.assertEqual(action2, "skip")
        self.assertEqual(name2, "ITM-SVC-001")
