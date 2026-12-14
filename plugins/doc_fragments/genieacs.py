# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations


class ModuleDocFragment(object):

    DOCUMENTATION = r"""
options:
  acs_url:
    description:
      - GenieACS NBI API URL, for example C(http://genieacs:7557).
      - Falls back to the E(ACS_URL) environment variable.
      - Do not put credentials in the URL; use O(acs_username) and O(acs_password).
    required: true
    type: str
  acs_username:
    description:
      - Basic-auth username for the NBI.
      - Falls back to the E(ACS_USER) environment variable.
    type: str
    default: ""
  acs_password:
    description:
      - Basic-auth password for the NBI. Never logged.
      - Falls back to the E(ACS_PASS) environment variable.
    type: str
    default: ""
  validate_certs:
    description:
      - Verify the NBI's TLS certificate when O(acs_url) uses C(https).
      - Set to V(false) only for a lab instance with a self-signed certificate.
      - Falls back to the E(ACS_VALIDATE_CERTS) environment variable.
    type: bool
    default: true
  ca_path:
    description:
      - Path to a PEM CA bundle that signed the NBI's certificate.
      - Falls back to the E(ACS_CA_PATH) environment variable.
    type: path
  timeout:
    description: HTTP timeout in seconds for each request to the NBI.
    type: int
    default: 30
  retries:
    description:
      - How many times to retry a read or an idempotent write when the NBI is unreachable
        or answers 429, 502, 503 or 504. Waits 1, 2, 4... seconds between tries.
      - Creating a device task is never retried.
    type: int
    default: 2
notes:
  - All modules in this collection belong to the C(geiserx.genieacs.genieacs) action group, so
    O(acs_url) and the credentials can be set once with C(module_defaults).
"""
