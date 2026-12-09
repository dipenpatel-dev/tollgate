"""
module_name: test_status.py
description: Tests for scripts/setup/status.py. Every run uses a throwaway home.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.1.0
ticket: TG-4
change_log:
  1.1.0: TG-5. The install manifest is read from <state>/config/manifest.json; no state folder prints "not set up" and exits 1.
  1.0.0: Initial test.
"""
import json
import os
import pathlib
import subprocess
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tests" / "harness"))

from throwaway_home import throwaway_home  # noqa: E402

STATUS = str(REPO / "scripts" / "setup" / "status.py")
# Built at run time so no secret shaped literal sits in this file.
FAKE_VALUE = "-".join(("synthetic", "value", "do", "not", "print"))
FAKE_CONFIG_KEYS = ("other", "env", "headers")


def run(env, *args):
    clean = {k: v for k, v in env.items() if not k.startswith("CLAUDE")}
    if "CLAUDE_CONFIG_DIR" in env:
        clean["CLAUDE_CONFIG_DIR"] = env["CLAUDE_CONFIG_DIR"]
    clean["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run([sys.executable, "-B", STATUS, *args], capture_output=True, text=True, env=clean)


def fake_config(with_jira):
    servers = {"other": {"env": {"KEY": FAKE_VALUE}, "headers": {FAKE_VALUE: FAKE_VALUE}}}
    if with_jira:
        servers["atlassian"] = {"type": "http", "url": "https://example.invalid/" + FAKE_VALUE}
    return json.dumps({"mcpServers": servers, "secret": FAKE_VALUE})


def tree(root):
    return sorted((str(p.relative_to(root)), p.read_bytes() if p.is_file() else b"")
                  for p in pathlib.Path(root).rglob("*"))


def write(path, text):
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_text(text, encoding="utf-8")


class Jira(unittest.TestCase):
    def check(self, text, expected):
        with throwaway_home() as (home, env):
            if text is not None:
                write(os.path.join(home, ".claude.json"), text)
            result = run(env, "--only", "jira")
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected + "\n", ""))

    def test_added(self):
        self.check(fake_config(True), "added")

    def test_server_absent(self):
        self.check(fake_config(False), "not added")

    def test_no_servers_key(self):
        self.check("{}", "not added")

    def test_file_absent(self):
        self.check(None, "not added")

    def test_project_level_server_does_not_count(self):
        self.check(json.dumps({"projects": {"/x": {"mcpServers": {"atlassian": {}}}}}), "not added")

    def test_invalid_json_and_wrong_shapes_are_unknown(self):
        for text in ("{not json " + FAKE_VALUE, "[]", '{"mcpServers": ["atlassian"]}', "[" * 100000):
            self.check(text, "unknown")

    def test_unreadable_is_unknown(self):
        with throwaway_home() as (home, env):
            os.mkdir(os.path.join(home, ".claude.json"))
            self.assertEqual(run(env, "--only", "jira").stdout, "unknown\n")

    def test_config_dir_set_is_unknown_unless_config_is_given(self):
        with throwaway_home() as (home, env):
            path = os.path.join(home, ".claude.json")
            write(path, fake_config(True))
            env["CLAUDE_CONFIG_DIR"] = os.path.join(home, "other")
            self.assertEqual(run(env, "--only", "jira").stdout, "unknown\n")
            self.assertEqual(run(env, "--only", "jira", "--config", path).stdout, "added\n")


class Report(unittest.TestCase):
    def test_exactly_three_lines_on_an_empty_home_and_nothing_written(self):
        with throwaway_home() as (home, env):
            before = tree(home)
            result = run(env)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "jira: not added\nsearch: not set up\nnightly: not set up\n")
            self.assertEqual(result.stderr, "")
            self.assertEqual(tree(home), before)

    def test_no_state_folder_says_not_set_up_and_exits_1(self):
        with throwaway_home() as (home, env):
            env = {k: v for k, v in env.items() if k != "TOLLGATE_STATE_DIR"}
            before = tree(home)
            result = run(env)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "not set up\n")
            self.assertEqual(result.stderr, "")
            self.assertEqual(tree(home), before)
            self.assertEqual(run(env, "--only", "jira").returncode, 0)

    def test_no_file_value_is_printed(self):
        with throwaway_home() as (home, env):
            config = os.path.join(home, "fake.json")
            manifest = os.path.join(home, "manifest.json")
            for with_jira in (True, False):
                write(config, fake_config(with_jira))
                write(manifest, json.dumps({"cron": [FAKE_VALUE], "version": FAKE_VALUE}))
                result = run(env, "--config", config, "--manifest", manifest)
                self.assertNotIn(FAKE_VALUE, result.stdout + result.stderr)
                self.assertEqual(len(result.stdout.splitlines()), 3)

    def search_line(self, venv, collection):
        with throwaway_home() as (home, env):
            index = os.path.join(home, "idx")
            write(env["TOLLGATE_PATHS"], "index: %s\n" % index)
            if venv:
                os.makedirs(os.path.join(env["TOLLGATE_STATE_DIR"], "venv"))
            if collection:
                os.makedirs(os.path.join(index, "vault"))
            return run(env).stdout.splitlines()[1]

    def test_search_needs_both_venv_and_collection(self):
        self.assertEqual(self.search_line(True, True), "search: set up")
        self.assertEqual(self.search_line(True, False), "search: not set up")
        self.assertEqual(self.search_line(False, True), "search: not set up")

    def test_search_unknown_when_paths_do_not_resolve(self):
        sys.path.insert(0, str(REPO / "scripts" / "setup"))
        import status
        self.assertEqual(status.search_status(None, None), "unknown")

    def nightly_line(self, text):
        with throwaway_home() as (home, env):
            if text is not None:
                write(os.path.join(env["TOLLGATE_STATE_DIR"], "config", "manifest.json"), text)
            return run(env).stdout.splitlines()[2]

    def test_nightly_states(self):
        self.assertEqual(self.nightly_line('{"cron": ["nightly-index"]}'), "nightly: set up")
        self.assertEqual(self.nightly_line('{"cron": []}'), "nightly: not set up")
        self.assertEqual(self.nightly_line("{}"), "nightly: not set up")
        self.assertEqual(self.nightly_line(None), "nightly: not set up")
        for bad in ("{broken", "[]", '{"cron": "nightly-index"}'):
            self.assertEqual(self.nightly_line(bad), "nightly: unknown")

    def test_bad_arguments_exit_2(self):
        with throwaway_home() as (home, env):
            for args in (("--only", "notion"), ("--nope",), ("--only",), ("--conf", "x")):
                self.assertEqual(run(env, *args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
