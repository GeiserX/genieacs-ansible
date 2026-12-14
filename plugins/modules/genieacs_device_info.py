#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to read devices from GenieACS."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_device_info
short_description: Read devices from GenieACS
description:
  - Query devices through the NBI and return a flat summary of each one, plus any parameters you ask for.
  - Read-only. It never changes anything in GenieACS.
version_added: "1.0.0"
author:
  - Sergio Fernandez (@GeiserX)
extends_documentation_fragment:
  - geiserx.genieacs.genieacs
  - ansible.builtin.action_common_attributes
attributes:
  check_mode:
    support: full
    details: The module changes nothing, so it runs the same in check mode.
  diff_mode:
    support: none
  platform:
    support: full
    platforms: all
    details: Runs wherever the module runs, usually the controller, and talks to the NBI over HTTP.
options:
  device_id:
    description: Return only this device. Cannot be combined with O(query).
    type: str
  query:
    description:
      - 'MongoDB-style query as a dict or a JSON string, for example V({"_tags": "managed"}).'
      - Unset returns every device, up to O(limit).
    type: raw
  parameters:
    description:
      - Extra parameter paths to read, for example C(InternetGatewayDevice.DeviceInfo.UpTime).
      - Each value appears under RV(devices[].parameters) keyed by its path.
    type: list
    elements: str
    default: []
  limit:
    description: Maximum number of devices to return. V(0) means no limit.
    type: int
    default: 0
  page_size:
    description: How many devices to fetch per NBI request.
    type: int
    default: 1000
"""

EXAMPLES = r"""
- name: Read one device
  geiserx.genieacs.genieacs_device_info:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    parameters:
      - InternetGatewayDevice.DeviceInfo.UpTime
  register: dev

- name: Find devices on an old firmware
  geiserx.genieacs.genieacs_device_info:
    acs_url: http://genieacs:7557
    query: {"InternetGatewayDevice.DeviceInfo.SoftwareVersion._value": "V100R001"}
  register: old_fw

- name: Count them
  ansible.builtin.debug:
    msg: "{{ old_fw.devices | length }} devices still on V100R001"
"""

RETURN = r"""
devices:
  description: The matching devices, sorted by ID.
  type: list
  elements: dict
  returned: always
  contains:
    id:
      description: GenieACS device ID.
      type: str
    manufacturer:
      description: Manufacturer from the device's identity.
      type: str
    oui:
      description: Manufacturer OUI.
      type: str
    product_class:
      description: Product class.
      type: str
    model:
      description: Product class, or the C(DeviceInfo.ModelName) parameter when the product class is empty.
      type: str
    serial:
      description: Serial number.
      type: str
    firmware:
      description: C(DeviceInfo.SoftwareVersion).
      type: str
    hardware:
      description: C(DeviceInfo.HardwareVersion).
      type: str
    last_inform:
      description: Time of the last inform, in ISO 8601.
      type: str
    registered:
      description: Time the device first registered, in ISO 8601.
      type: str
    connection_request_url:
      description: The device's connection request URL.
      type: str
    ip:
      description: Host part of the connection request URL.
      type: str
    tags:
      description: Device tags.
      type: list
      elements: str
    parameters:
      description: The values of O(parameters), keyed by path. A missing parameter is V(null).
      type: dict
  sample:
    - id: 202BC1-BM632w-000001
      manufacturer: Huawei Technologies Co., Ltd.
      product_class: BM632w
      firmware: V100R001IRQC56B017
      tags: [managed]
      parameters: {"InternetGatewayDevice.DeviceInfo.UpTime": 3600}
"""

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    SUMMARY_PROJECTION,
    connect,
    device_summary,
    fail,
    genieacs_argument_spec,
    param_value,
    parse_query,
)


def main():
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            device_id=dict(type="str"),
            query=dict(type="raw"),
            parameters=dict(type="list", elements="str", default=[]),
            limit=dict(type="int", default=0),
            page_size=dict(type="int", default=1000),
        ),
        mutually_exclusive=[("device_id", "query")],
        supports_check_mode=True,
    )
    params = module.params
    try:
        if params["device_id"] is not None:
            if not params["device_id"]:
                raise ValueError("device_id is empty. Leave it unset to read every device.")
            query = {"_id": params["device_id"]}
        else:
            query = parse_query(params["query"])
    except ValueError as exc:
        module.fail_json(msg=str(exc))

    client = connect(module)
    projection = SUMMARY_PROJECTION + [p for p in params["parameters"] if p not in SUMMARY_PROJECTION]
    try:
        raw = client.list_devices(query, projection=projection, limit=params["limit"], page_size=params["page_size"])
    except GenieACSError as exc:
        fail(module, exc)

    devices = []
    for doc in raw:
        item = device_summary(doc)
        item["parameters"] = {p: param_value(doc, p) for p in params["parameters"]}
        devices.append(item)
    module.exit_json(changed=False, devices=devices)


if __name__ == "__main__":
    main()
