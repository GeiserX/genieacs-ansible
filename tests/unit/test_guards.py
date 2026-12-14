# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Repo rules that a reviewer would otherwise have to remember."""

from __future__ import annotations

import ast
import glob
import os
import sys

import pytest
import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODULES = sorted(glob.glob(os.path.join(REPO, "plugins", "modules", "*.py")))
MODULE_UTILS = sorted(glob.glob(os.path.join(REPO, "plugins", "module_utils", "*.py")))
ALL_PLUGINS = sorted(glob.glob(os.path.join(REPO, "plugins", "*", "*.py")))
MODULE_NAMES = [os.path.basename(m)[:-3] for m in MODULES]
OWN_PREFIX = "ansible_collections.geiserx.genieacs.plugins.module_utils."


def imports_of(path: str) -> set[str]:
    tree = ast.parse(open(path, encoding="utf-8").read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                names.add("." * node.level + (node.module or ""))
            else:
                names.add(node.module)
    return names


def allowed_import(name: str) -> bool:
    top = name.split(".")[0]
    return (top in sys.stdlib_module_names or name == "__future__"
            or name.startswith("ansible.module_utils.") or name.startswith(OWN_PREFIX))


@pytest.mark.parametrize("path", MODULES + MODULE_UTILS, ids=os.path.basename)
def test_modules_import_only_stdlib_and_ansible_module_utils(path):
    """Keeps the code free of third-party deps and cleanly dual-licensable."""
    bad = sorted(n for n in imports_of(path) if not allowed_import(n))
    assert not bad, f"{path} imports {bad}"


def test_import_guard_can_fail():
    assert not allowed_import("requests")
    assert not allowed_import("ansible.errors")
    assert not allowed_import("..module_utils.genieacs_client")


def doc_blocks(path: str):
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("DOCUMENTATION", "EXAMPLES", "RETURN"):
                    yield target.id, node.value.value


@pytest.mark.parametrize("path", ALL_PLUGINS, ids=os.path.basename)
def test_doc_blocks_are_valid_yaml(path):
    """A doc block that fails to parse makes ansible-inventory silently return an empty inventory."""
    for name, text in doc_blocks(path):
        try:
            yaml.safe_load(text)
        except yaml.YAMLError as exc:
            pytest.fail(f"{os.path.basename(path)} {name} is not valid YAML: {exc}")


@pytest.mark.parametrize("path", MODULES, ids=os.path.basename)
def test_module_has_all_doc_blocks(path):
    names = {n for n, _t in doc_blocks(path)}
    assert names == {"DOCUMENTATION", "EXAMPLES", "RETURN"}


def test_password_is_no_log():
    from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import genieacs_argument_spec

    assert genieacs_argument_spec()["acs_password"]["no_log"] is True


@pytest.mark.parametrize("path", MODULES, ids=os.path.basename)
def test_module_uses_shared_argument_spec(path):
    source = open(path, encoding="utf-8").read()
    assert "genieacs_argument_spec(" in source or "run_script_module(" in source
    assert "acs_password=dict(" not in source


def test_every_module_is_in_the_action_group():
    runtime = yaml.safe_load(open(os.path.join(REPO, "meta", "runtime.yml")))
    assert sorted(runtime["action_groups"]["genieacs"]) == MODULE_NAMES


def test_every_module_is_documented():
    usage = open(os.path.join(REPO, "docs", "usage.md"), encoding="utf-8").read()
    readme = open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
    missing = [m for m in MODULE_NAMES if m not in usage or m not in readme]
    assert not missing, f"not in README.md and docs/usage.md: {missing}"


def test_galaxy_version_has_a_changelog_entry():
    galaxy = yaml.safe_load(open(os.path.join(REPO, "galaxy.yml")))
    changelog = open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8").read()
    assert f"## {galaxy['version']} " in changelog
