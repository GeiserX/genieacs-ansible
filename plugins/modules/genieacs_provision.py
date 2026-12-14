#!/usr/bin/python
# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ansible module to manage GenieACS provision scripts."""

from __future__ import annotations

DOCUMENTATION = r"""
module: genieacs_provision
short_description: Manage GenieACS provision scripts
description:
  - Create, update or delete provision scripts on a GenieACS instance.
  - GenieACS checks the JavaScript syntax on upload. A script with a syntax error fails the task
    with the error GenieACS reports.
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
    description: Provision name.
    required: true
    type: str
  state:
    description: Whether the provision should exist.
    type: str
    choices: [present, absent]
    default: present
  script:
    description:
      - JavaScript provision script.
      - One of O(script) or O(script_file) is required when O(state=present).
    type: str
  script_file:
    description:
      - Path of a file holding the provision script, on the host that runs the module.
      - The file is not copied from the controller. When the file is on the controller, run the task there
        (C(hosts=localhost), the inventory's local connection, or C(delegate_to=localhost)), or read it with
        a C(file) lookup into O(script).
    type: path
seealso:
  - module: geiserx.genieacs.genieacs_preset
  - module: geiserx.genieacs.genieacs_virtual_parameter
"""

EXAMPLES = r"""
- name: Upload a provision script
  geiserx.genieacs.genieacs_provision:
    acs_url: http://genieacs:7557
    name: set_inform_interval
    script: |
      const interval = args[0] || "3600";
      declare("InternetGatewayDevice.ManagementServer.PeriodicInformInterval",
              {value: 1}, {value: [interval, "xsd:unsignedInt"]});

- name: Upload from a file kept in git
  geiserx.genieacs.genieacs_provision:
    acs_url: http://genieacs:7557
    name: my_provision
    script_file: provisions/my_provision.js

- name: Delete a provision
  geiserx.genieacs.genieacs_provision:
    acs_url: http://genieacs:7557
    name: old_provision
    state: absent
"""

RETURN = r"""
name:
  description: The provision name.
  type: str
  returned: always
  sample: set_inform_interval
"""

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_script import run_script_module


def main():
    run_script_module("provisions")


if __name__ == "__main__":
    main()
