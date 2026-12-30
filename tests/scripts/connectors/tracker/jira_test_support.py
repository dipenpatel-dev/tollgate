# Module:      jira_test_support.py
# Description: Shared helpers for the Jira sync and drift tests: a fake Jira site that keeps state, and a ticket maker.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; nothing here touches the network or a real vault
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import json
import urllib.error
import uuid
from pathlib import Path
from unittest import mock

from connectors.comms import jira_connector as jira
from connectors.tracker import jira_adapter
from connectors.tracker.ticket_files import render_initial_state
from tracker_test_support import TrackerCase

ADDRESS = "https://api.example.invalid"
ISSUE = ADDRESS + "/rest/api/2/issue"
TEMPLATE = Path(tracker_test_support.SCRIPTS, "connectors", "tracker", "ticket_state_template.md")
TRANSITIONS = {"1": "To Do", "2": "In Progress", "3": "Done", "4": "Review"}


class JiraSite:
    """A fake Jira site that remembers one issue and records every call."""

    def __init__(self, key: str = "HL-5", status: str = "To Do") -> None:
        self.key = key
        self.issue = {"summary": "", "status": status, "description": None}
        self.comments: list[str] = []
        self.calls: list[dict] = []
        self.missing = False
        self.no_self_transition = False
        self.fail_comment = False
        self.transitions = dict(TRANSITIONS)

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, "kwargs": kwargs})
        path = url[len(ISSUE):]
        body = json.loads(kwargs["data"]) if kwargs.get("data") else {}
        if method == "GET" and path.startswith("/" + self.key + "?"):
            return self._get_issue(url)
        if method == "PUT":
            self.issue.update(body["fields"])
        elif method == "POST" and path.endswith("/comment"):
            if self.fail_comment:
                raise OSError("down")
            self.comments.append(body["body"])
        elif method == "GET" and path.endswith("/transitions"):
            transitions = [{"id": i, "to": {"name": n}} for i, n in self.transitions.items()
                           if not (self.no_self_transition and n == self.issue["status"])]
            return {"status": 200, "body": json.dumps({"transitions": transitions})}
        elif method == "POST" and path.endswith("/transitions"):
            self.issue["status"] = self.transitions[body["transition"]["id"]]
        return {"status": 200, "body": "{}"}

    def _get_issue(self, url: str) -> dict:
        if self.missing:
            raise urllib.error.HTTPError(url, 404, "x", {}, None)
        fields = {"summary": self.issue["summary"], "status": {"name": self.issue["status"]},
                  "description": self.issue["description"]}
        return {"status": 200, "body": json.dumps({"key": self.key, "fields": fields})}

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def writes(self) -> list[dict]:
        return [c for c in self.calls if c["method"] != "GET"]

    def writes_to(self, method: str, suffix: str = "") -> list[dict]:
        return [c for c in self.calls if c["method"] == method and c["url"].endswith(suffix)]


class JiraSyncCase(TrackerCase):
    KEY = "HL-5"

    def setUp(self) -> None:
        super().setUp()
        self.secret = "tgfake-" + uuid.uuid4().hex
        self.site = JiraSite(self.KEY)
        self.client = jira.JiraClient(ADDRESS, self.secret, self.site)
        for patcher in (mock.patch.object(jira_adapter, "jira_client", lambda env: self.client),
                        mock.patch.object(jira.time, "sleep")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.run_cli(["route", "add", "HL", "jira"])
        self.folder = self.tickets / "HL" / self.KEY

    def make_ticket(self, title: str = "A new ticket", status: str = "BACKLOG", priority: str = "P2",
                    scope: str = "scripts", status_line: bool = False) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        text = render_initial_state(TEMPLATE.read_text(encoding="utf-8"), key=self.KEY, title=title,
                                    priority=priority, scope=scope, repo="demo-repo", work_type="feature",
                                    today="2026-01-02")
        if status_line:
            text = text.replace("status: BACKLOG", "status: null") + f"\nStatus: {status}\n"
        else:
            text = text.replace("status: BACKLOG", f"status: {status}")
        path = self.folder / f"{self.KEY}-state.md"
        path.write_text(text, encoding="utf-8")
        return path

    def write_session(self, name: str, text: str, append: bool = False) -> Path:
        path = self.folder / f"{self.KEY}-session-{name}.md"
        old = path.read_text(encoding="utf-8") if append else ""
        path.write_text(old + text, encoding="utf-8")
        return path

    def ledger(self):
        from connectors.tracker.sync_ledger import ledger_path, load_ledger
        return load_ledger(ledger_path(self.state / "tracker", self.KEY))
