# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dynamic inventory plugin for GenieACS."""

from __future__ import annotations

DOCUMENTATION = r"""
name: genieacs
short_description: GenieACS dynamic inventory plugin
description:
  - Reads CPE devices from the GenieACS NBI API and adds each one as an inventory host.
  - Groups hosts by manufacturer, model, firmware and tags, and supports C(compose),
    C(groups) and C(keyed_groups) like the C(constructed) plugin.
  - The inventory file name must end in C(genieacs.yml) or C(genieacs.yaml).
  - CPEs are managed through the ACS, not over SSH. By default every host gets
    C(ansible_connection=local), so modules run on the controller and reach GenieACS from there.
author:
  - Sergio Fernandez (@GeiserX)
version_added: "0.1.0"
extends_documentation_fragment:
  - constructed
  - inventory_cache
options:
  plugin:
    description: Always C(geiserx.genieacs.genieacs).
    required: true
    choices: [geiserx.genieacs.genieacs]
  acs_url:
    description: GenieACS NBI API URL, for example C(http://genieacs:7557).
    required: true
    type: str
    env:
      - name: ACS_URL
  acs_username:
    description: Basic-auth username for the NBI API.
    type: str
    default: ""
    env:
      - name: ACS_USER
  acs_password:
    description: Basic-auth password for the NBI API.
    type: str
    default: ""
    env:
      - name: ACS_PASS
  validate_certs:
    description: Verify the NBI's TLS certificate when O(acs_url) uses C(https).
    type: bool
    default: true
    env:
      - name: ACS_VALIDATE_CERTS
  ca_path:
    description: Path to a PEM CA bundle that signed the NBI's certificate.
    type: path
    env:
      - name: ACS_CA_PATH
  device_query:
    description:
      - MongoDB-style query to filter devices, as a JSON string or a mapping.
      - 'Example V({"_tags": "managed"}) to only include tagged devices.'
    type: raw
    default: ""
  limit:
    description: Maximum number of devices to fetch. V(0) means no limit.
    type: int
    default: 0
  page_size:
    description: How many devices to fetch per NBI request.
    type: int
    default: 1000
  groups_from:
    description: Which built-in groups to create.
    type: list
    elements: str
    choices: [manufacturer, model, firmware, tags]
    default: [manufacturer, model, firmware, tags]
  parameters:
    description:
      - Extra parameter paths to read for each device, for example C(InternetGatewayDevice.DeviceInfo.UpTime).
      - Their values appear in the C(genieacs_parameters) host variable, keyed by path, for use in
        C(compose), C(groups) and C(keyed_groups).
    type: list
    elements: str
    default: []
  connection_local:
    description:
      - Set C(ansible_connection=local) and C(ansible_python_interpreter=auto_silent) on the C(genieacs)
        group, so playbooks that target devices run the modules on the controller, which then talks to the NBI.
      - Set to V(false) if you really connect to your CPEs over SSH.
    type: bool
    default: true
  timeout:
    description: HTTP request timeout in seconds.
    type: int
    default: 30
  retries:
    description: Retries when the NBI is unreachable or answers 429, 502, 503 or 504.
    type: int
    default: 2
"""

EXAMPLES = r"""
# Minimal: every device
plugin: geiserx.genieacs.genieacs
acs_url: http://genieacs:7557

# Only managed devices, with an extra parameter and custom groups
plugin: geiserx.genieacs.genieacs
acs_url: https://acs.example.net:7557
acs_username: ansible
device_query: {"_tags": "managed"}
parameters:
  - InternetGatewayDevice.DeviceInfo.UpTime
groups_from: [manufacturer, model, tags]
keyed_groups:
  - key: genieacs_oui
    prefix: oui
groups:
  stale: genieacs_last_inform < '2026-12-01'
compose:
  uptime: genieacs_parameters['InternetGatewayDevice.DeviceInfo.UpTime']
cache: true
cache_plugin: ansible.builtin.jsonfile
cache_connection: ~/.cache/genieacs-inventory
cache_timeout: 300
"""

import hashlib
import re

from ansible.errors import AnsibleParserError
from ansible.plugins.inventory import BaseInventoryPlugin, Cacheable, Constructable
from ansible.utils.display import Display

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import GenieACSError
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    SUMMARY_PROJECTION,
    client_from_params,
    device_summary,
    param_value,
    parse_query,
)

display = Display()

# Host variable name -> device_summary() key. Order is the order they are set.
HOST_VARS = (
    ("genieacs_id", "id"),
    ("genieacs_manufacturer", "manufacturer"),
    ("genieacs_oui", "oui"),
    ("genieacs_product_class", "product_class"),
    ("genieacs_model", "model"),
    ("genieacs_serial", "serial"),
    ("genieacs_firmware", "firmware"),
    ("genieacs_hardware", "hardware"),
    ("genieacs_last_inform", "last_inform"),
    ("genieacs_registered", "registered"),
    ("genieacs_connection_request_url", "connection_request_url"),
    ("genieacs_ip", "ip"),
    ("genieacs_tags", "tags"),
    ("genieacs_parameters", "parameters"),
)

GROUP_FIELDS = (("manufacturer", "manufacturer"), ("model", "model"), ("firmware", "firmware"))


def _safe_group(name) -> str:
    """Sanitize a string into a valid Ansible host or group name."""
    return re.sub(r"[^A-Za-z0-9_]", "_", str(name)).strip("_").lower()


class InventoryModule(BaseInventoryPlugin, Constructable, Cacheable):
    NAME = "geiserx.genieacs.genieacs"

    def verify_file(self, path: str) -> bool:
        if super().verify_file(path):
            return path.endswith(("genieacs.yml", "genieacs.yaml"))
        return False

    def _fetch(self) -> list[dict]:
        try:
            query = parse_query(self.get_option("device_query"), "device_query")
        except ValueError as exc:
            raise AnsibleParserError(str(exc)) from None
        params = {k: self.get_option(k) for k in (
            "acs_url", "acs_username", "acs_password", "validate_certs", "ca_path", "timeout", "retries")}
        if not params["acs_url"]:
            raise AnsibleParserError("acs_url is required: set it in the inventory file or the ACS_URL environment variable")
        extra = self.get_option("parameters") or []
        projection = SUMMARY_PROJECTION + [p for p in extra if p not in SUMMARY_PROJECTION]
        try:
            client = client_from_params(params)
            raw = client.list_devices(query, projection=projection, limit=self.get_option("limit"),
                                      page_size=self.get_option("page_size"))
        except GenieACSError as exc:
            raise AnsibleParserError(f"Failed to fetch devices from GenieACS: {exc}") from None
        devices = []
        for doc in raw:
            item = device_summary(doc)
            item["parameters"] = {p: param_value(doc, p) for p in extra}
            devices.append(item)
        return devices

    def parse(self, inventory, loader, path, cache=True):
        super().parse(inventory, loader, path, cache)
        self._read_config_data(path)

        cache_key = self.get_cache_key(path)
        use_cache = self.get_option("cache") and cache
        update_cache = self.get_option("cache") and not cache
        devices = None
        if use_cache:
            try:
                devices = self._cache[cache_key]
            except KeyError:
                update_cache = True
        if devices is None:
            devices = self._fetch()
        if update_cache:
            self._cache[cache_key] = devices

        self._populate(devices)

    def _populate(self, devices: list[dict]) -> None:
        groups_from = self.get_option("groups_from")
        strict = self.get_option("strict")
        self.inventory.add_group("genieacs")
        if self.get_option("connection_local"):
            self.inventory.set_variable("genieacs", "ansible_connection", "local")
            # Discover the controller's Python once per host without a warning per CPE.
            self.inventory.set_variable("genieacs", "ansible_python_interpreter", "auto_silent")

        seen: dict[str, str] = {}
        for dev in devices:
            device_id = dev.get("id")
            if not device_id:
                continue
            hostname = _safe_group(device_id)
            if not hostname:
                display.warning(f"GenieACS device ID '{device_id}' has no usable characters for a hostname. Skipping it.")
                continue
            if hostname in seen:
                other = seen[hostname]
                digest = hashlib.sha1(device_id.encode("utf-8")).hexdigest()
                size = 8
                while f"{hostname}_{digest[:size]}" in seen and size < len(digest):
                    size += 4
                hostname = f"{hostname}_{digest[:size]}"
                display.warning(
                    f"GenieACS device ID '{device_id}' sanitizes to the same hostname as '{other}'. "
                    f"Using '{hostname}' for it."
                )
            seen[hostname] = device_id
            self.inventory.add_host(hostname, group="genieacs")

            hostvars = {var: dev.get(key) for var, key in HOST_VARS}
            for var, value in hostvars.items():
                self.inventory.set_variable(hostname, var, "" if value is None else value)
            if dev.get("ip"):
                self.inventory.set_variable(hostname, "ansible_host", dev["ip"])

            for kind, key in GROUP_FIELDS:
                if kind in groups_from:
                    self._add_to(kind, dev.get(key), hostname)
            if "tags" in groups_from:
                for tag in dev.get("tags") or []:
                    self._add_to("tag", tag, hostname)

            self._set_composite_vars(self.get_option("compose"), hostvars, hostname, strict=strict)
            self._add_host_to_composed_groups(self.get_option("groups"), hostvars, hostname, strict=strict)
            self._add_host_to_keyed_groups(self.get_option("keyed_groups"), hostvars, hostname, strict=strict)

    def _add_to(self, prefix: str, value, hostname: str) -> None:
        suffix = _safe_group(value) if value else ""
        if not suffix:
            return
        group = f"{prefix}_{suffix}"
        self.inventory.add_group(group)
        self.inventory.add_child(group, hostname)
