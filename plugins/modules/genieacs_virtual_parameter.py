#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to manage GenieACS virtual parameter scripts."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_virtual_parameter
short_description: Manage GenieACS virtual parameters
description:
  - Create, update or delete virtual parameter scripts on a GenieACS instance.
  - A virtual parameter is a script that computes a parameter (such as a normalised WAN IP)
    and shows it under C(VirtualParameters.<name>) on every device.
  - GenieACS checks the JavaScript syntax on upload. A script with a syntax error fails the task
    with the error GenieACS reports.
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
    description: Virtual parameter name.
    required: true
    type: str
  state:
    description: Whether the virtual parameter should exist.
    type: str
    choices: [present, absent]
    default: present
  script:
    description:
      - JavaScript virtual parameter script. It must return C({writable, value}).
      - One of O(script) or O(script_file) is required when O(state=present).
    type: str
  script_file:
    description:
      - Path of a file holding the script, on the host that runs the module.
      - The file is not copied from the controller. When the file is on the controller, run the task there
        (C(hosts=localhost), the inventory's local connection, or C(delegate_to=localhost)), or read it with
        a C(file) lookup into O(script).
    type: path
seealso:
  - module: geiserx.genieacs.genieacs_provision
"""

EXAMPLES = r"""
- name: Expose the WAN IP under one name for TR-098 and TR-181 devices
  geiserx.genieacs.genieacs_virtual_parameter:
    acs_url: http://genieacs:7557
    name: wan_ip
    script: |
      const igd = declare("InternetGatewayDevice.WANDevice.*.WANConnectionDevice.*.WANIPConnection.*.ExternalIPAddress", {value: Date.now()});
      const dev = declare("Device.IP.Interface.*.IPv4Address.*.IPAddress", {value: Date.now()});
      let ip = "";
      for (const p of igd) if (p.value && p.value[0]) ip = p.value[0];
      if (!ip) for (const p of dev) if (p.value && p.value[0]) ip = p.value[0];
      return {writable: false, value: [ip, "xsd:string"]};

- name: Upload from a file kept in git
  geiserx.genieacs.genieacs_virtual_parameter:
    acs_url: http://genieacs:7557
    name: wan_ip
    script_file: virtual_parameters/wan_ip.js

- name: Delete a virtual parameter
  geiserx.genieacs.genieacs_virtual_parameter:
    acs_url: http://genieacs:7557
    name: wan_ip
    state: absent
"""

RETURN = r"""
name:
  description: The virtual parameter name.
  type: str
  returned: always
  sample: wan_ip
"""

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_script import run_script_module


def main():
    run_script_module("virtual_parameters")


if __name__ == "__main__":
    main()
