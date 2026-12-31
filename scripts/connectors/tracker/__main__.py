# Module:      __main__.py
# Description: Entry point for python3 -m connectors.tracker (with the scripts folder on the module path).
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tracker connector command line entry
# Version:     1.0
# ChangeLog:
#   - First version.

import sys

from connectors.tracker.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
