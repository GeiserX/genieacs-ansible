#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to manage GenieACS presets."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_preset
short_description: Manage GenieACS presets
description:
  - Create, update or delete presets on a GenieACS instance through the NBI API.
  - A preset matches devices with a precondition and runs configurations (usually provisions) on them.
  - The module always manages O(precondition), O(events), O(weight) and the configurations
    (O(provisions) or O(configurations)). When you leave one unset, its default is written.
  - O(channel), O(schedule) and fields that the module has no option for are kept as they are in
    GenieACS when you leave them unset.
version_added: "0.1.0"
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
    description: Preset name. GenieACS stores it as the preset's C(_id).
    required: true
    type: str
  state:
    description: Whether the preset should exist.
    type: str
    choices: [present, absent]
    default: present
  precondition:
    description:
      - Which devices the preset applies to.
      - 'A MongoDB-style query as a JSON string or a dict, for example V({"_tags": "managed"}),
        or a GenieACS 1.2 expression string such as V(DeviceID.ProductClass = "BM632w").'
      - JSON preconditions are compared by value, so key order and spacing never cause a change.
    type: raw
    default: ""
  events:
    description:
      - Dict of CWMP event names to booleans. Common events are C(0 BOOTSTRAP), C(1 BOOT),
        C(2 PERIODIC), C(4 VALUE CHANGE) and C(6 CONNECTION REQUEST).
    type: dict
    default: {}
  provisions:
    description:
      - Provisions to run. Each item is a list whose first element is the provision name and
        whose other elements are its arguments.
      - Shorthand for O(configurations) entries of type C(provision).
      - Leaving both O(provisions) and O(configurations) unset means an empty list.
    type: list
    elements: list
  configurations:
    description:
      - The raw GenieACS configurations list, for configuration types other than C(provision).
      - 'Example: C([{"type": "add_tag", "tag": "managed"}]).'
    type: list
    elements: dict
  weight:
    description: Preset weight. When presets conflict, the higher weight wins.
    type: int
    default: 0
  channel:
    description:
      - Fault channel of the preset. A fault on one channel does not block presets on other channels.
      - Unset means unmanaged.
    type: str
  schedule:
    description:
      - Cron-like schedule that limits when the preset applies. Unset means unmanaged.
    type: str
"""

EXAMPLES = r"""
- name: Set the inform interval on managed devices
  geiserx.genieacs.genieacs_preset:
    acs_url: http://genieacs:7557
    name: inform_interval
    precondition: {"_tags": "managed"}
    events:
      "2 PERIODIC": true
    provisions:
      - ["set_inform_interval", "3600"]

- name: Tag every new device on bootstrap
  geiserx.genieacs.genieacs_preset:
    acs_url: http://genieacs:7557
    name: tag_new
    events:
      "0 BOOTSTRAP": true
    configurations:
      - type: add_tag
        tag: new

- name: Delete a preset
  geiserx.genieacs.genieacs_preset:
    acs_url: http://genieacs:7557
    name: old_preset
    state: absent
"""

RETURN = r"""
preset:
  description: The preset as stored in GenieACS after the run. Empty when O(state=absent).
  type: dict
  returned: always
  sample: {"precondition": "{\"_tags\":\"managed\"}", "events": {"2 PERIODIC": true}, "weight": 0,
           "configurations": [{"type": "provision", "name": "set_inform_interval", "args": ["3600"]}]}
"""

import json

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    connect,
    fail,
    genieacs_argument_spec,
    json_equal,
)


def _precondition_text(value) -> str:
    if isinstance(value, dict):
        return json.dumps(value, separators=(",", ":"))
    return "" if value is None else str(value)


def _same_precondition(old, new) -> bool:
    """Compare JSON preconditions by value and expression strings by text."""
    if old == new:
        return True
    try:
        return json_equal(json.loads(old), json.loads(new))
    except (TypeError, ValueError):
        return False


def desired_preset(params: dict, existing: dict | None) -> dict:
    """Build the preset body: managed keys from params, unmanaged ones kept from GenieACS."""
    preset = {k: v for k, v in (existing or {}).items() if k != "_id"}
    if params["configurations"] is not None:
        configurations = params["configurations"]
    else:
        configurations = [{"type": "provision", "name": p[0], "args": list(p[1:])}
                          for p in params["provisions"] or []]
    preset.update(
        precondition=_precondition_text(params["precondition"]),
        events=params["events"] or {},
        configurations=configurations,
        weight=params["weight"],
    )
    for key in ("channel", "schedule"):
        if params[key] is not None:
            preset[key] = params[key]
    if existing and _same_precondition(existing.get("precondition", ""), preset["precondition"]):
        preset["precondition"] = existing.get("precondition", "")
    return preset


def main():
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            precondition=dict(type="raw", default=""),
            events=dict(type="dict", default={}),
            provisions=dict(type="list", elements="list"),
            configurations=dict(type="list", elements="dict"),
            weight=dict(type="int", default=0),
            channel=dict(type="str"),
            schedule=dict(type="str"),
        ),
        mutually_exclusive=[("provisions", "configurations")],
        supports_check_mode=True,
    )
    params = module.params
    name = params["name"]

    for item in params["provisions"] or []:
        if not item:
            module.fail_json(msg="Each provisions item needs at least the provision name, for example ['my_provision', 'arg1']")
    if not isinstance(params["precondition"], (str, dict)) and params["precondition"] is not None:
        module.fail_json(msg="precondition must be a string or a dict")

    client = connect(module)
    try:
        existing = client.get_preset(name)
    except GenieACSError as exc:
        fail(module, exc)
    before = {k: v for k, v in (existing or {}).items() if k != "_id"}

    if params["state"] == "absent":
        result = dict(changed=existing is not None, preset={})
        if module._diff:
            result["diff"] = dict(before=before, after={})
        if existing is not None and not module.check_mode:
            try:
                client.delete_preset(name)
            except GenieACSError as exc:
                fail(module, exc)
        module.exit_json(**result)

    after = desired_preset(params, existing)
    changed = existing is None or not json_equal(after, before)
    result = dict(changed=changed, preset=after)
    if module._diff:
        result["diff"] = dict(before=before, after=after)
    if changed and not module.check_mode:
        try:
            client.put_preset(name, after)
        except GenieACSError as exc:
            fail(module, exc)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
