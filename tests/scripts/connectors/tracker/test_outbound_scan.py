# Module:      test_outbound_scan.py
# Description: Tests for the outbound scan wrapper: clean text, a secret, PHI, and a scan that cannot run.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; every sensitive looking value is built from pieces at run time
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import unittest
from unittest import mock

from connectors.comms import comms_common
from connectors.tracker.outbound_scan import UNAVAILABLE, scan_outbound


def fake_credential() -> str:
    return "pass" + "word=" + "Zz9Yy8Xx7Ww6Vv5Uu4"


def fake_ssn() -> str:
    return "patient SSN 123" + "-45-" + "6789"


class TestScanOutbound(unittest.TestCase):
    def test_clean_text_returns_none(self) -> None:
        self.assertIsNone(scan_outbound("Add a retry to the sync step"))

    def test_a_secret_returns_its_label_only(self) -> None:
        found = scan_outbound("note " + fake_credential())
        self.assertEqual(found, "secret:CREDENTIAL")
        self.assertNotIn("Zz9Yy8", found)

    def test_phi_returns_its_label_only(self) -> None:
        found = scan_outbound(fake_ssn())
        self.assertTrue(found.startswith("phi:SSN"), found)
        self.assertNotIn("6789", found)

    def test_a_secret_wins_over_phi_when_both_are_present(self) -> None:
        self.assertTrue(scan_outbound(fake_ssn() + " " + fake_credential()).startswith("secret:"))

    def test_a_scan_that_cannot_run_fails_closed(self) -> None:
        with mock.patch.object(comms_common.vault_write_scan, "scan_text", side_effect=RuntimeError("boom")):
            self.assertEqual(scan_outbound("clean text"), UNAVAILABLE)
        self.assertEqual(UNAVAILABLE, "scan-unavailable")

    def test_scan_or_none_returning_none_is_unavailable(self) -> None:
        with mock.patch.object(comms_common.vault_write_scan, "scan_or_none", return_value=None):
            self.assertEqual(scan_outbound("clean text"), "scan-unavailable")


if __name__ == "__main__":
    unittest.main()
