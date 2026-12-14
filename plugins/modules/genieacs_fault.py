#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to list and clear GenieACS faults."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_fault
short_description: List and clear GenieACS faults
description:
  - Find the faults that match a device, a channel or a query, and clear them.
  - Clearing a preset fault (channel V(default) or a preset channel) lets GenieACS apply the presets again
    at the next inform.
  - "Clearing a task fault (channel C(task_<id>)) also deletes that task in GenieACS: the task does not run
    again. To retry the task instead, use the Retry action in the GenieACS UI or queue the task again
    with M(geiserx.genieacs.genieacs_task)."
  - "To list faults without clearing them, run the task with C(check_mode: true). It returns the
    matching faults and changes nothing."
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
    support: none
  platform:
    support: full
    platforms: all
    details: Runs wherever the module runs, usually the controller, and talks to the NBI over HTTP.
options:
  fault_id:
    description: Clear this one fault. Its ID is C(<device_id>:<channel>).
    type: str
  device_id:
    description: Clear the faults of this device.
    type: str
  channel:
    description: Clear the faults on this channel, for example C(default) or C(task).
    type: str
  query:
    description: MongoDB-style query on fault fields, as a dict or a JSON string.
    type: raw
  state:
    description: V(absent) clears the matching faults.
    type: str
    choices: [absent]
    default: absent
notes:
  - With none of O(fault_id), O(device_id), O(channel) or O(query) set, the module refuses to run,
    so one typo cannot clear every fault in the fleet. Use O(query={}) on purpose for that.
"""

EXAMPLES = r"""
- name: List a device's faults without clearing them
  geiserx.genieacs.genieacs_fault:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
  check_mode: true
  register: faults

- name: Clear the device's faults so its presets run again
  geiserx.genieacs.genieacs_fault:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"

- name: Clear every fault with code cwmp.9002
  geiserx.genieacs.genieacs_fault:
    acs_url: http://genieacs:7557
    query: {"code": "cwmp.9002"}
"""

RETURN = r"""
faults:
  description: The faults that matched, as GenieACS stored them before this run.
  type: list
  elements: dict
  returned: always
  sample:
    - _id: "202BC1-BM632w-000001:default"
      device: 202BC1-BM632w-000001
      channel: default
      code: cwmp.9002
      message: Internal error
      retries: 3
      timestamp: "2026-12-14T12:50:31.716Z"
cleared:
  description: How many faults this run cleared. V(0) in check mode.
  type: int
  returned: always
"""

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    connect,
    fail,
    genieacs_argument_spec,
    parse_query,
)


def build_query(params: dict) -> dict:
    for key in ("fault_id", "device_id", "channel"):
        if params[key] is not None and not params[key]:
            raise ValueError(f"{key} is empty, which would clear faults on every device. Give a value or leave it unset.")
    query = dict(parse_query(params["query"]) or {})
    if params["fault_id"]:
        query["_id"] = params["fault_id"]
    if params["device_id"]:
        query["device"] = params["device_id"]
    if params["channel"]:
        query["channel"] = params["channel"]
    if not query and params["query"] not in ({}, "{}"):
        raise ValueError("The filter is empty. Set query: {} to clear every fault on purpose.")
    return query


def main():
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            fault_id=dict(type="str"),
            device_id=dict(type="str"),
            channel=dict(type="str"),
            query=dict(type="raw"),
            state=dict(type="str", default="absent", choices=["absent"]),
        ),
        required_one_of=[("fault_id", "device_id", "channel", "query")],
        supports_check_mode=True,
    )
    try:
        query = build_query(module.params)
    except ValueError as exc:
        module.fail_json(msg=str(exc))

    client = connect(module)
    try:
        faults = client.list_faults(query or None)
    except GenieACSError as exc:
        fail(module, exc)

    cleared = 0
    if not module.check_mode:
        for fault in faults:
            try:
                client.delete_fault(fault["_id"])
            except GenieACSError as exc:
                fail(module, exc, faults=faults, cleared=cleared)
            cleared += 1
    module.exit_json(changed=bool(faults), faults=faults, cleared=cleared)


if __name__ == "__main__":
    main()
