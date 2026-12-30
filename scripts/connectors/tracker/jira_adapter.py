# Module:      jira_adapter.py
# Description: The jira tracker: gets a ready client from the connector registry and registers the Jira verbs.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       client setup only; the verbs live in jira_create.py, jira_sync.py and jira_drift.py
# Version:     1.0
# ChangeLog:
#   - First version: create only.
#   - B-03: sync and drift verbs.

from __future__ import annotations

from typing import Mapping

from connectors import registry
from connectors.comms import jira_connector
from connectors.tracker.adapters import Adapter, register_adapter
from connectors.tracker.jira_create import run_create
from connectors.tracker.jira_drift import run_drift
from connectors.tracker.jira_sync import run_sync
from core.paths import NotSetUp

ADAPTER_NAME = "jira"
CONNECTOR_NAME = "jira"


def jira_client(env: Mapping[str, str]) -> jira_connector.JiraClient:
    """A ready Jira client. With no terminal and no setup, raise NotSetUp before any network call."""
    try:
        on = registry.is_on(CONNECTOR_NAME, env)
    except NotSetUp:
        on = False
    if not on and not registry.interactive(env):
        raise NotSetUp(registry.how_to_set_up(CONNECTOR_NAME))
    return registry.ensure(CONNECTOR_NAME, env)


register_adapter(Adapter(ADAPTER_NAME, {"create": run_create, "sync": run_sync, "drift": run_drift}))
