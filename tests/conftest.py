# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Make ``ansible_collections.geiserx.genieacs`` importable from a plain checkout."""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))


def _collections_root() -> str:
    parent = os.path.dirname(REPO)
    if (os.path.basename(REPO) == "genieacs" and os.path.basename(parent) == "geiserx"
            and os.path.basename(os.path.dirname(parent)) == "ansible_collections"):
        return os.path.dirname(os.path.dirname(parent))
    root = tempfile.mkdtemp(prefix="genieacs-coll-")
    atexit.register(shutil.rmtree, root, True)
    os.makedirs(os.path.join(root, "ansible_collections", "geiserx"))
    os.symlink(REPO, os.path.join(root, "ansible_collections", "geiserx", "genieacs"))
    return root


COLLECTIONS_ROOT = _collections_root()
sys.path.insert(0, COLLECTIONS_ROOT)


@pytest.fixture
def nbi():
    from mock_nbi import MockNBI

    server = MockNBI()
    server.url = server.serve()
    yield server
    server.stop()
