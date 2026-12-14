#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to manage tags on GenieACS devices."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_tag
short_description: Add or remove tags on a GenieACS device
description:
  - Make sure a device has, or does not have, the given tags.
  - Tags are how presets and the inventory plugin select devices, so this module is the usual
    way to move a device into or out of a rollout group.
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
  device_id:
    description: The GenieACS device ID.
    required: true
    type: str
  tags:
    description: Tags to add or remove.
    required: true
    type: list
    elements: str
  state:
    description:
      - V(present) adds the tags the device lacks. V(absent) removes the tags the device has.
      - Other tags on the device are left alone unless O(purge=true).
    type: str
    choices: [present, absent]
    default: present
  purge:
    description:
      - With O(state=present), also remove every tag not listed in O(tags).
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Move a device into the canary group
  geiserx.genieacs.genieacs_tag:
    acs_url: http://genieacs:7557
    device_id: "{{ genieacs_id }}"
    tags: [canary]

- name: Take the device out of the canary group
  geiserx.genieacs.genieacs_tag:
    acs_url: http://genieacs:7557
    device_id: "{{ genieacs_id }}"
    tags: [canary]
    state: absent
"""

RETURN = r"""
tags:
  description: The device's tags after the run (the expected tags in check mode).
  type: list
  elements: str
  returned: always
  sample: [canary, managed]
added:
  description: Tags added by this run.
  type: list
  elements: str
  returned: always
removed:
  description: Tags removed by this run.
  type: list
  elements: str
  returned: always
"""

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    connect,
    fail,
    genieacs_argument_spec,
)


def plan(current: list, wanted: list, state: str, purge: bool) -> tuple[list, list]:
    """Return ``(add, remove)`` in a stable order."""
    if state == "absent":
        return [], [t for t in dict.fromkeys(wanted) if t in current]
    add = [t for t in dict.fromkeys(wanted) if t not in current]
    remove = [t for t in current if t not in wanted] if purge else []
    return add, remove


def main():
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            device_id=dict(type="str", required=True),
            tags=dict(type="list", elements="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            purge=dict(type="bool", default=False),
        ),
        supports_check_mode=True,
    )
    params = module.params
    device_id = params["device_id"]
    if any(not t for t in params["tags"]):
        module.fail_json(msg="tags must not contain empty strings")

    client = connect(module)
    try:
        device = client.get_device(device_id, projection=["_tags"])
    except GenieACSError as exc:
        fail(module, exc)
    if device is None:
        module.fail_json(msg=f"No such device in GenieACS: {device_id}")

    current = list(device.get("_tags") or [])
    add, remove = plan(current, params["tags"], params["state"], params["purge"])
    after = [t for t in current if t not in remove] + add

    if (add or remove) and not module.check_mode:
        try:
            for tag in add:
                client.add_tag(device_id, tag)
            for tag in remove:
                client.remove_tag(device_id, tag)
        except GenieACSError as exc:
            fail(module, exc)

    result = dict(changed=bool(add or remove), tags=after, added=add, removed=remove)
    if module._diff:
        result["diff"] = dict(before={"tags": current}, after={"tags": after})
    module.exit_json(**result)


if __name__ == "__main__":
    main()
