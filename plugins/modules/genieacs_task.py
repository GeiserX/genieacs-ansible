#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to create tasks on GenieACS devices."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_task
short_description: Create a task on a GenieACS CPE device
description:
  - Queue a task (reboot, factory reset, firmware download, get or set parameter values,
    add, delete or refresh objects) on a device managed by GenieACS.
  - By default GenieACS sends the device a connection request and waits up to O(timeout_ms)
    for it to run the task. If the device does not answer in time, the task stays queued and
    runs at the device's next inform. RV(executed) tells the two cases apart.
  - A task is an action, not a state, so every run reports C(changed).
version_added: "0.1.0"
author:
  - Sergio Fernandez (@GeiserX)
extends_documentation_fragment:
  - geiserx.genieacs.genieacs
  - ansible.builtin.action_common_attributes
attributes:
  check_mode:
    support: full
    details: In check mode the module only checks that the device exists in GenieACS.
  diff_mode:
    support: none
  platform:
    support: full
    platforms: all
    details: Runs wherever the module runs, usually the controller, and talks to the NBI over HTTP.
options:
  device_id:
    description: The GenieACS device ID, for example C(202BC1-BM632w-000001).
    required: true
    type: str
  task_name:
    description: Task type.
    required: true
    type: str
    choices:
      - reboot
      - factoryReset
      - download
      - getParameterValues
      - setParameterValues
      - addObject
      - deleteObject
      - refreshObject
  parameter_names:
    description: Parameter paths to read. Required for O(task_name=getParameterValues).
    type: list
    elements: str
  parameter_values:
    description:
      - "C([path, value]) or C([path, value, type]) items to write. Required for O(task_name=setParameterValues)."
      - Example C([["InternetGatewayDevice.LANDevice.1.WLANConfiguration.1.SSID", "MySSID", "xsd:string"]]).
    type: list
    elements: list
  object_name:
    description:
      - TR-069 object path. Required for O(task_name=addObject), O(task_name=deleteObject)
        and O(task_name=refreshObject).
      - Example C(InternetGatewayDevice.WANDevice.1.WANConnectionDevice.).
    type: str
  file_id:
    description:
      - Name of a file uploaded to GenieACS, for example with M(geiserx.genieacs.genieacs_file).
        Required for O(task_name=download).
    type: str
  file_type:
    description: TR-069 file type for O(task_name=download), for example C(1 Firmware Upgrade Image).
    type: str
  target_file_name:
    description: File name the device stores the download under, for O(task_name=download).
    type: str
  connection_request:
    description:
      - Ask the device to connect now. Set to V(false) to only queue the task for the next inform.
    type: bool
    default: true
  timeout_ms:
    description: How long GenieACS waits for the device to run the task, in milliseconds.
    type: int
    default: 3000
  skip_if_queued:
    description:
      - Do nothing when the same task (same name and same values) is already queued for the device.
        The module then reports no change and returns the queued task.
      - Use it to make a rollout play safe to run again, so a device that is offline does not
        collect one firmware download per run.
    type: bool
    default: false
seealso:
  - module: geiserx.genieacs.genieacs_file
  - module: geiserx.genieacs.genieacs_device_info
"""

EXAMPLES = r"""
- name: Reboot a CPE device
  geiserx.genieacs.genieacs_task:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    task_name: reboot

- name: Set the WiFi SSID
  geiserx.genieacs.genieacs_task:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    task_name: setParameterValues
    parameter_values:
      - ["InternetGatewayDevice.LANDevice.1.WLANConfiguration.1.SSID", "NewSSID", "xsd:string"]

- name: Push firmware
  geiserx.genieacs.genieacs_task:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    task_name: download
    file_id: "firmware-v2.0.bin"
    file_type: "1 Firmware Upgrade Image"
    timeout_ms: 10000

- name: Push firmware once, even if the play runs again before the device comes online
  geiserx.genieacs.genieacs_task:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    task_name: download
    file_id: "firmware-v2.0.bin"
    skip_if_queued: true

- name: Refresh an object tree at the next inform, without waking the device
  geiserx.genieacs.genieacs_task:
    acs_url: http://genieacs:7557
    device_id: "202BC1-BM632w-000001"
    task_name: refreshObject
    object_name: "InternetGatewayDevice.WANDevice.1."
    connection_request: false
"""

RETURN = r"""
task:
  description:
    - The task object returned by GenieACS. Empty in check mode.
    - With O(skip_if_queued=true) and a matching task already queued, the queued task.
  type: dict
  returned: always
  sample: {"_id": "6b1fe610cc3dbaa7a9de4901", "name": "reboot", "device": "202BC1-BM632w-000001",
           "timestamp": "2026-12-14T12:50:24.111Z"}
executed:
  description:
    - V(true) when the device ran the task before O(timeout_ms) ran out.
    - V(false) when GenieACS did not confirm that the device ran the task. Usually the task is queued and
      runs at the next inform, but a task that raised a fault stays queued and does not run again by
      itself. Clearing that fault with M(geiserx.genieacs.genieacs_fault) deletes the task. To run it
      again, use Retry in the GenieACS UI or queue it again with this module. Check the device's faults
      with M(geiserx.genieacs.genieacs_fault) in check mode before you choose. Always V(false) in check
      mode.
  type: bool
  returned: always
"""

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    connect,
    fail,
    genieacs_argument_spec,
    json_equal,
)

OBJECT_TASKS = ("addObject", "deleteObject", "refreshObject")


def build_task(params: dict) -> dict:
    name = params["task_name"]
    task: dict = {"name": name}
    if name == "getParameterValues":
        task["parameterNames"] = params["parameter_names"]
    elif name == "setParameterValues":
        task["parameterValues"] = params["parameter_values"]
    elif name == "download":
        task["file"] = params["file_id"]
        if params["file_type"]:
            task["fileType"] = params["file_type"]
        if params["target_file_name"]:
            task["targetFileName"] = params["target_file_name"]
    elif name in OBJECT_TASKS:
        task["objectName"] = params["object_name"]
    return task


# Fields GenieACS adds to a queued task. Everything else is the task payload.
SERVER_TASK_FIELDS = frozenset(("_id", "device", "timestamp", "expiry", "fault", "retries"))


def same_task(queued: dict, task: dict) -> bool:
    """A queued task matches when its payload equals the one we would send, in both directions."""
    payload = {k: v for k, v in queued.items() if k not in SERVER_TASK_FIELDS}
    return json_equal(payload, task)


def main():
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            device_id=dict(type="str", required=True),
            task_name=dict(
                type="str", required=True,
                choices=["reboot", "factoryReset", "download", "getParameterValues",
                         "setParameterValues"] + list(OBJECT_TASKS),
            ),
            parameter_names=dict(type="list", elements="str"),
            parameter_values=dict(type="list", elements="list"),
            object_name=dict(type="str"),
            file_id=dict(type="str"),
            file_type=dict(type="str"),
            target_file_name=dict(type="str"),
            connection_request=dict(type="bool", default=True),
            timeout_ms=dict(type="int", default=3000),
            skip_if_queued=dict(type="bool", default=False),
        ),
        required_if=[
            ("task_name", "getParameterValues", ("parameter_names",)),
            ("task_name", "setParameterValues", ("parameter_values",)),
            ("task_name", "download", ("file_id",)),
            ("task_name", "addObject", ("object_name",)),
            ("task_name", "deleteObject", ("object_name",)),
            ("task_name", "refreshObject", ("object_name",)),
        ],
        supports_check_mode=True,
    )
    params = module.params
    for item in params["parameter_values"] or []:
        if len(item) not in (2, 3):
            module.fail_json(msg=f"Each parameter_values item must be [path, value] or [path, value, type], got {item!r}")

    task = build_task(params)
    client = connect(module)

    if params["skip_if_queued"]:
        try:
            queued = client.list_tasks({"device": params["device_id"], "name": task["name"]})
        except GenieACSError as exc:
            fail(module, exc)
        match = next((q for q in queued if same_task(q, task)), None)
        if match is not None:
            module.exit_json(changed=False, task=match, executed=False,
                             msg=f"The same {task['name']} task is already queued")

    if module.check_mode:
        try:
            device = client.get_device(params["device_id"], projection=["_id"])
        except GenieACSError as exc:
            fail(module, exc)
        if device is None:
            module.fail_json(msg=f"No such device in GenieACS: {params['device_id']}")
        module.exit_json(changed=True, task={}, executed=False, msg=f"Would create task {task['name']}")

    try:
        result, executed = client.create_task(
            params["device_id"], task,
            timeout_ms=params["timeout_ms"],
            connection_request=params["connection_request"],
        )
    except GenieACSError as exc:
        fail(module, exc)
    module.exit_json(changed=True, task=result, executed=executed)


if __name__ == "__main__":
    main()
