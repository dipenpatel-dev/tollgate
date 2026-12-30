# Module:      outbound_scan.py
# Description: One scan of the exact text about to leave this machine, using the shared secret and PHI rules.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       returns a label or None; never returns or logs the text itself
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

from connectors.comms import comms_common

UNAVAILABLE = "scan-unavailable"


def scan_outbound(text: str) -> str | None:
    """None when the text is clean, else a short label: scan-unavailable, secret:LABEL or phi:LABEL."""
    result = comms_common.vault_write_scan.scan_or_none(text)
    if result is None:
        return UNAVAILABLE
    if result.redacted:
        return f"secret:{result.redacted[0]}"
    if result.phi:
        return f"phi:{result.phi[0]}"
    return None
