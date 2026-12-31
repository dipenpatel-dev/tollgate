# Module:      test_example_routes.py
# Description: The shipped example routes file loads with the registered tracker names.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; reads one file in the repo, no network
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import unittest

from connectors.tracker import routes
from connectors.tracker.adapters import adapter_names, load_builtin
from tracker_test_support import SCRIPTS

EXAMPLE = SCRIPTS / "connectors" / "tracker" / "tracker-routes.example.json"


class TestExampleRoutes(unittest.TestCase):
    def test_the_example_loads_with_the_registered_trackers(self) -> None:
        load_builtin()
        loaded = routes.load_routes(EXAMPLE, adapter_names())
        self.assertEqual(sorted(loaded), ["HL", "TG"])
        self.assertEqual(loaded["HL"].tracker, "jira")
        self.assertEqual(len(loaded["HL"].statuses), 1)
        self.assertEqual(len(loaded["HL"].issue_types), 1)
        self.assertEqual(loaded["TG"].tracker, "local")


if __name__ == "__main__":
    unittest.main()
