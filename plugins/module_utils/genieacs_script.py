# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared logic for the script resources: provisions and virtual parameters.

Imports only the Python standard library and ``ansible.module_utils``.
"""

from __future__ import annotations

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    connect,
    fail,
    genieacs_argument_spec,
)


def run_script_module(collection: str) -> None:
    """Run genieacs_provision (``provisions``) or genieacs_virtual_parameter (``virtual_parameters``)."""
    module = AnsibleModule(
        argument_spec=genieacs_argument_spec(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            script=dict(type="str"),
            script_file=dict(type="path"),
        ),
        mutually_exclusive=[("script", "script_file")],
        required_if=[("state", "present", ("script", "script_file"), True)],
        supports_check_mode=True,
    )
    name = module.params["name"]
    state = module.params["state"]

    script = module.params["script"]
    if state == "present" and module.params["script_file"]:
        try:
            with open(module.params["script_file"], encoding="utf-8") as fh:
                script = fh.read()
        except OSError as exc:
            module.fail_json(msg=f"Cannot read script_file: {exc}")
    if state == "present" and not script:
        module.fail_json(msg="The script is empty. Set script or script_file to the JavaScript to upload.")

    client = connect(module)
    try:
        existing = client.get_script(collection, name)
    except GenieACSError as exc:
        fail(module, exc)
    before = existing.get("script", "") if existing else ""

    after = script if state == "present" else ""
    changed = (existing is not None) if state == "absent" else (existing is None or before != after)

    result = dict(changed=changed, name=name)
    if module._diff:
        result["diff"] = dict(
            before=before, after=after,
            before_header=f"{collection}/{name} (GenieACS)",
            after_header=f"{collection}/{name} (desired)",
        )
    if changed and not module.check_mode:
        try:
            if state == "absent":
                client.delete_script(collection, name)
            else:
                client.put_script(collection, name, script)
        except GenieACSError as exc:
            fail(module, exc)
    module.exit_json(**result)
