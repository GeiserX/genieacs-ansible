# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers shared by the modules and the inventory plugin.

Imports only the Python standard library and ``ansible.module_utils``.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

from ansible.module_utils.basic import env_fallback

from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import (
    GenieACSClient,
    GenieACSError,
)

# Fields the inventory and genieacs_device_info read to build a device summary.
# Both TR-098 (InternetGatewayDevice) and TR-181 (Device) roots are listed.
SUMMARY_PROJECTION = [
    "_id",
    "_deviceId",
    "_lastInform",
    "_registered",
    "_tags",
    "InternetGatewayDevice.DeviceInfo.SoftwareVersion",
    "InternetGatewayDevice.DeviceInfo.HardwareVersion",
    "InternetGatewayDevice.DeviceInfo.ModelName",
    "InternetGatewayDevice.ManagementServer.ConnectionRequestURL",
    "Device.DeviceInfo.SoftwareVersion",
    "Device.DeviceInfo.HardwareVersion",
    "Device.DeviceInfo.ModelName",
    "Device.ManagementServer.ConnectionRequestURL",
]

_ROOTS = ("InternetGatewayDevice", "Device")


def genieacs_argument_spec(**extra) -> dict:
    """Connection options every module takes (documented in the doc fragment)."""
    spec = dict(
        acs_url=dict(type="str", required=True, fallback=(env_fallback, ["ACS_URL"])),
        acs_username=dict(type="str", default="", fallback=(env_fallback, ["ACS_USER"])),
        acs_password=dict(type="str", default="", no_log=True, fallback=(env_fallback, ["ACS_PASS"])),
        validate_certs=dict(type="bool", default=True, fallback=(env_fallback, ["ACS_VALIDATE_CERTS"])),
        ca_path=dict(type="path", fallback=(env_fallback, ["ACS_CA_PATH"])),
        timeout=dict(type="int", default=30),
        retries=dict(type="int", default=2),
    )
    spec.update(extra)
    return spec


def client_from_params(params: dict) -> GenieACSClient:
    return GenieACSClient(
        params["acs_url"],
        params.get("acs_username") or "",
        params.get("acs_password") or "",
        timeout=params.get("timeout") or 30,
        validate_certs=params.get("validate_certs", True),
        ca_path=params.get("ca_path"),
        retries=params.get("retries") or 0,
    )


def connect(module) -> GenieACSClient:
    """Build the client from module params, or fail the module with a clear message."""
    try:
        return client_from_params(module.params)
    except GenieACSError as exc:
        fail(module, exc)


def fail(module, exc: GenieACSError, **kwargs):
    """Report a client error the same way in every module."""
    if exc.status is not None:
        kwargs["status"] = exc.status
    module.fail_json(msg=str(exc), **kwargs)


def json_equal(a, b) -> bool:
    """Compare two JSON values as GenieACS stores them.

    Key order does not matter, and numbers compare by value (GenieACS returns ``1.0``
    as ``1``). Booleans are never numbers: ``True`` is not ``1``, which plain ``==``
    would accept.
    """
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(json_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def parse_query(value, option: str = "query") -> dict | None:
    """Accept a MongoDB-style query as a dict or a JSON string. Empty means no filter."""
    if value is None or value == "" or value == {}:
        return None
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        raise ValueError(f"{option} must be a JSON object or a dict, got {type(value).__name__}")
    try:
        parsed = json.loads(value)
    except ValueError as exc:
        raise ValueError(f"{option} must be a JSON object such as '{{\"_tags\": \"managed\"}}': {exc}") from None
    if not isinstance(parsed, dict):
        raise ValueError(f"{option} must be a JSON object, got {type(parsed).__name__}")
    return parsed


def param_value(device: dict, path: str):
    """Read a TR-069 parameter's ``_value`` from a device document by dotted path."""
    cur = device
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    if isinstance(cur, dict):
        return cur.get("_value")
    return cur


def _first(device: dict, suffix: str):
    for root in _ROOTS:
        value = param_value(device, f"{root}.{suffix}")
        if value not in (None, ""):
            return value
    return None


def _host_of(url) -> str:
    if not url or not isinstance(url, str):
        return ""
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def device_summary(device: dict) -> dict:
    """Flatten a GenieACS device document into the fields people group and filter by.

    GenieACS keeps identity in ``_deviceId`` and the rest in the TR-098 or
    TR-181 parameter tree. A ``summary`` object (written by some tools and
    by version 0.1 test fixtures) is used only as a fallback.
    """
    ident = device.get("_deviceId") or {}
    legacy = device.get("summary") or {}

    def legacy_get(key):
        value = legacy.get(key)
        if isinstance(value, dict):
            value = value.get("_value", value.get("value"))
        return value or ""

    cr_url = _first(device, "ManagementServer.ConnectionRequestURL") or ""
    tags = device.get("_tags") or []
    return {
        "id": device.get("_id", ""),
        "manufacturer": ident.get("_Manufacturer") or legacy_get("manufacturer"),
        "oui": ident.get("_OUI") or "",
        "product_class": ident.get("_ProductClass") or legacy_get("productClass"),
        "model": (ident.get("_ProductClass") or legacy_get("productClass")
                  or _first(device, "DeviceInfo.ModelName") or legacy_get("modelName")),
        "serial": ident.get("_SerialNumber") or legacy_get("serialNumber"),
        "firmware": _first(device, "DeviceInfo.SoftwareVersion") or legacy_get("softwareVersion"),
        "hardware": _first(device, "DeviceInfo.HardwareVersion") or legacy_get("hardwareVersion"),
        "last_inform": device.get("_lastInform") or legacy_get("lastInform"),
        "registered": device.get("_registered") or "",
        "connection_request_url": cr_url,
        "ip": _host_of(cr_url) or legacy_get("ip"),
        "tags": list(tags) if isinstance(tags, list) else [tags],
    }
