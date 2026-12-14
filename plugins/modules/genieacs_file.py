#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to manage files (firmware, configuration) stored in GenieACS."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_file
short_description: Upload or delete GenieACS files such as firmware images
description:
  - Upload a file to GenieACS so devices can download it with a C(download) task, or delete it.
  - GenieACS does not expose a checksum of stored files. The module treats a stored file as
    up to date when its size and its metadata (O(file_type), O(oui), O(product_class), O(version))
    match. A changed file of exactly the same size is not detected; give each firmware build its
    own name (for example C(fw-2.0.1.bin)) or set O(force=true).
version_added: "1.0.0"
author:
  - Sergio Fernandez (@GeiserX)
extends_documentation_fragment:
  - geiserx.genieacs.genieacs
  - ansible.builtin.action_common_attributes
attributes:
  check_mode:
    support: full
  diff_mode:
    support: full
  platform:
    support: full
    platforms: all
    details: Runs wherever the module runs, usually the controller, and talks to the NBI over HTTP.
options:
  name:
    description: File name in GenieACS. Tasks refer to the file by this name.
    required: true
    type: str
  state:
    description: Whether the file should exist.
    type: str
    choices: [present, absent]
    default: present
  src:
    description:
      - Path of the file to upload, on the host that runs the module. Required when O(state=present).
      - The file is not copied from the controller. When the file is on the controller, run the task there
        (C(hosts=localhost), the inventory's local connection, or C(delegate_to=localhost)).
    type: path
  file_type:
    description: TR-069 file type.
    type: str
    default: 1 Firmware Upgrade Image
    choices:
      - 1 Firmware Upgrade Image
      - 2 Web Content
      - 3 Vendor Configuration File
      - 4 Tone File
      - 5 Ringer File
  oui:
    description: OUI of the devices the file is for. Empty matches any.
    type: str
    default: ""
  product_class:
    description: Product class of the devices the file is for. Empty matches any.
    type: str
    default: ""
  version:
    description: Version string of the file, shown in the GenieACS UI.
    type: str
    default: ""
  force:
    description: Upload even when size and metadata already match.
    type: bool
    default: false
seealso:
  - module: geiserx.genieacs.genieacs_task
"""

EXAMPLES = r"""
- name: Upload a firmware image
  geiserx.genieacs.genieacs_file:
    acs_url: http://genieacs:7557
    name: BM632w-2.0.1.bin
    src: firmware/BM632w-2.0.1.bin
    oui: 202BC1
    product_class: BM632w
    version: 2.0.1

- name: Push it to one device
  geiserx.genieacs.genieacs_task:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    task_name: download
    file_id: BM632w-2.0.1.bin
    file_type: 1 Firmware Upgrade Image

- name: Delete an old image
  geiserx.genieacs.genieacs_file:
    acs_url: http://genieacs:7557
    name: BM632w-1.0.0.bin
    state: absent
"""

RETURN = r"""
file:
  description: Size and metadata of the file after the run. Empty when O(state=absent).
  type: dict
  returned: always
  sample: {"length": 8388608, "fileType": "1 Firmware Upgrade Image", "oui": "202BC1",
           "productClass": "BM632w", "version": "2.0.1"}
"""

import os

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    connect,
    fail,
    genieacs_argument_spec,
)

FILE_TYPES = [
    "1 Firmware Upgrade Image",
    "2 Web Content",
    "3 Vendor Configuration File",
    "4 Tone File",
    "5 Ringer File",
]


def describe(stored: dict | None) -> dict:
    """Reduce a GenieACS file document to the fields the module compares."""
    if not stored:
        return {}
    meta = stored.get("metadata") or {}
    return {
        "length": stored.get("length"),
        "fileType": meta.get("fileType", ""),
        "oui": meta.get("oui", ""),
        "productClass": meta.get("productClass", ""),
        "version": meta.get("version", ""),
    }


def main():
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            src=dict(type="path"),
            file_type=dict(type="str", default=FILE_TYPES[0], choices=FILE_TYPES),
            oui=dict(type="str", default=""),
            product_class=dict(type="str", default=""),
            version=dict(type="str", default=""),
            force=dict(type="bool", default=False),
        ),
        required_if=[("state", "present", ("src",))],
        supports_check_mode=True,
    )
    params = module.params
    name = params["name"]

    client = connect(module)
    try:
        before = describe(client.get_file(name))
    except GenieACSError as exc:
        fail(module, exc)

    if params["state"] == "absent":
        changed = bool(before)
        if changed and not module.check_mode:
            try:
                client.delete_file(name)
            except GenieACSError as exc:
                fail(module, exc)
        result = dict(changed=changed, file={})
        if module._diff:
            result["diff"] = dict(before=before, after={})
        module.exit_json(**result)

    src = params["src"]
    if not os.path.isfile(src):
        module.fail_json(msg=f"src is not a readable file: {src}")
    after = {
        "length": os.path.getsize(src),
        "fileType": params["file_type"],
        "oui": params["oui"],
        "productClass": params["product_class"],
        "version": params["version"],
    }
    changed = params["force"] or before != after
    if changed and not module.check_mode:
        try:
            with open(src, "rb") as fh:
                data = fh.read()
        except OSError as exc:
            module.fail_json(msg=f"Cannot read src: {exc}")
        try:
            client.put_file(name, data, params["file_type"], params["oui"],
                            params["product_class"], params["version"])
        except GenieACSError as exc:
            fail(module, exc)
        after["length"] = len(data)  # what was sent, even if src changed since the size check
    result = dict(changed=changed, file=after)
    if module._diff:
        result["diff"] = dict(before=before, after=after)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
