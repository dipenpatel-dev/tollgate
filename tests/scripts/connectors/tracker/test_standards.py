# Module:      test_standards.py
# Description: Package standards for the tracker connector (NF-4): imports, no vault folder names, headers, short typed functions.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; reads the connector source files
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import ast
import re
import sys
import unittest

from core import paths
from tracker_test_support import ROOT, SCRIPTS

PACKAGE_DIR = SCRIPTS / "connectors" / "tracker"
TEST_DIR = ROOT / "tests" / "scripts" / "connectors" / "tracker"
ALLOWED_OUTSIDE = {"connectors", "core"}
MAX_FUNCTION_LINES = 40
EM_DASH_CODE = 0x2014
SKIP_HINTS = {"__main__.py", "__init__.py", "tracker.py"}


def sources(folder=PACKAGE_DIR) -> list:
    return sorted(folder.glob("*.py"))


def top_level_modules(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def layout_names() -> set[str]:
    names = set(paths.LAYOUT.values()) | set(paths._VAULT_CHILDREN.values())
    names.update(f"{paths.LAYOUT[key]}/{sub}" for key, subs in paths.LAYOUT_SUBDIRS for sub in subs)
    return names


class TestStandards(unittest.TestCase):
    def test_the_b01_files_exist(self) -> None:
        present = {p.name for p in PACKAGE_DIR.iterdir()}
        for expected in ("routes.py", "adapters.py", "cli.py", "args.py", "ticket_files.py", "ticket_state_template.md",
                         "local_adapter.py", "plane_adapter.py", "__init__.py", "__main__.py", "tracker.py"):
            self.assertIn(expected, present)

    def test_top_level_imports_are_standard_library_connectors_or_core(self) -> None:
        allowed = set(sys.stdlib_module_names) | ALLOWED_OUTSIDE
        for path in sources():
            outside = top_level_modules(ast.parse(path.read_text(encoding="utf-8"))) - allowed
            self.assertEqual(outside, set(), f"{path.name} imports {sorted(outside)}")

    def test_no_string_equals_a_vault_folder_name_from_the_path_loader(self) -> None:
        banned = layout_names()
        self.assertIn("/", "".join(banned))
        for folder in (PACKAGE_DIR, TEST_DIR):
            for path in sources(folder):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        self.assertNotIn(node.value.strip("/"), banned, f"{path.name}: {node.value!r}")

    def test_the_check_would_catch_a_literal_folder_name(self) -> None:
        literal = next(iter(paths.LAYOUT.values()))
        tree = ast.parse(f"x = {literal!r}")
        found = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value in layout_names()]
        self.assertEqual(found, [literal])

    def test_no_print_calls_no_todo_no_em_dash(self) -> None:
        for path in sources():
            text = path.read_text(encoding="utf-8")
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotEqual(node.func.id, "print", path.name)
            self.assertNotIn("TODO", text)
            self.assertNotIn(chr(EM_DASH_CODE), text)

    def test_functions_are_forty_lines_or_fewer(self) -> None:
        for path in sources():
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    length = node.end_lineno - node.lineno + 1
                    self.assertLessEqual(length, MAX_FUNCTION_LINES, f"{path.name}:{node.name}")

    def test_every_function_has_type_hints(self) -> None:
        for path in sources():
            if path.name in SKIP_HINTS:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.FunctionDef):
                    self.assertIsNotNone(node.returns, f"{path.name}:{node.name}")
                    for arg in node.args.args + node.args.kwonlyargs:
                        if arg.arg not in ("self", "cls"):
                            self.assertIsNotNone(arg.annotation, f"{path.name}:{node.name}:{arg.arg}")

    def test_every_file_has_the_header_fields(self) -> None:
        for path in sources():
            head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:14])
            for field in ("Author:      Dipen Patel (dipenpatel-dev)", "Date:", "Scope:", "ChangeLog:"):
                self.assertIn(field, head, f"{path.name} {field}")

    def test_no_real_host_or_person_words(self) -> None:
        pattern = re.compile(r"https?://[A-Za-z0-9.-]+\.(?:us|lan|local|internal|home)\b|/Users/|infisical", re.I)
        for folder in (PACKAGE_DIR, TEST_DIR):
            for path in folder.iterdir():
                if path.is_file() and path.name != "test_standards.py":
                    self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), str(path))


if __name__ == "__main__":
    unittest.main()
