# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the collection tarball, install it, and drive it with the real Ansible CLIs."""

from __future__ import annotations

import glob
import json
import os
import socket
import subprocess
import sys

import pytest

from mock_nbi import MockNBI, make_device

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PLAYBOOKS = os.path.join(REPO, "tests", "integration", "playbooks")
BIN = os.path.dirname(sys.executable)

pytestmark = pytest.mark.skipif(
    not os.path.exists(os.path.join(BIN, "ansible-playbook")),
    reason="ansible-core CLIs are not installed next to this Python",
)


@pytest.fixture(scope="session")
def installed(tmp_path_factory):
    """Build and install the collection exactly as a user would."""
    work = tmp_path_factory.mktemp("galaxy")
    subprocess.run([os.path.join(BIN, "ansible-galaxy"), "collection", "build", "--force",
                    "--output-path", str(work), REPO], check=True, capture_output=True)
    tarball = glob.glob(str(work / "geiserx-genieacs-*.tar.gz"))[0]
    coll = work / "collections"
    subprocess.run([os.path.join(BIN, "ansible-galaxy"), "collection", "install", "-p", str(coll), tarball],
                   check=True, capture_output=True)
    return {"tarball": tarball, "collections": str(coll)}


def run(installed, tool, *args, env=None, cwd=None):
    full_env = dict(os.environ, ANSIBLE_COLLECTIONS_PATH=installed["collections"], ANSIBLE_NOCOLOR="1",
                    ANSIBLE_LOCALHOST_WARNING="0", ANSIBLE_INVENTORY_UNPARSED_WARNING="0",
                    PYTHONWARNINGS="ignore", ANSIBLE_PYTHON_INTERPRETER=sys.executable)
    for key in ("ACS_URL", "ACS_USER", "ACS_PASS"):
        full_env.pop(key, None)
    full_env.update(env or {})
    return subprocess.run([os.path.join(BIN, tool)] + list(args), env=full_env, cwd=cwd,
                          capture_output=True, text=True, timeout=300, check=False)


def test_tarball_ships_only_the_collection(installed):
    listing = subprocess.run(["tar", "tzf", installed["tarball"]], capture_output=True, text=True, check=True).stdout
    names = listing.split()
    assert "plugins/modules/genieacs_tag.py" in names
    assert "meta/runtime.yml" in names
    assert not [n for n in names if n.startswith(("tests", "docs", ".beads", ".github", ".claude"))]


@pytest.mark.parametrize("playbook", ["config_as_code.yml", "devices.yml"])
def test_playbook(installed, nbi, playbook):
    res = run(installed, "ansible-playbook", os.path.join(PLAYBOOKS, playbook), env={"ACS_URL": nbi.url})
    assert res.returncode == 0, res.stdout + res.stderr
    assert "failed=0" in res.stdout


def test_check_mode_changes_nothing_and_shows_diff(installed, nbi, tmp_path):
    pb = tmp_path / "pb.yml"
    pb.write_text("""
- hosts: localhost
  gather_facts: false
  tasks:
    - geiserx.genieacs.genieacs_provision:
        acs_url: "{{ lookup('env', 'ACS_URL') }}"
        name: p1
        script: "log('v2');"
    - geiserx.genieacs.genieacs_preset:
        acs_url: "{{ lookup('env', 'ACS_URL') }}"
        name: pre1
        weight: 7
    - geiserx.genieacs.genieacs_tag:
        acs_url: "{{ lookup('env', 'ACS_URL') }}"
        device_id: 202BC1-BM632w-000100
        tags: [newtag]
    - geiserx.genieacs.genieacs_task:
        acs_url: "{{ lookup('env', 'ACS_URL') }}"
        device_id: 202BC1-BM632w-000100
        task_name: reboot
""")
    nbi.data["provisions"]["p1"] = {"_id": "p1", "script": "log('v1');"}
    res = run(installed, "ansible-playbook", str(pb), "--check", "--diff", env={"ACS_URL": nbi.url})
    assert res.returncode == 0, res.stdout + res.stderr
    assert "-log('v1');" in res.stdout and "+log('v2');" in res.stdout
    assert '"weight": 7' in res.stdout
    assert "newtag" in res.stdout
    assert "changed=4" in res.stdout
    assert [m for m, _p in nbi.requests if m != "GET"] == []
    assert nbi.data["provisions"]["p1"]["script"] == "log('v1');"


def test_check_mode_task_fails_for_unknown_device(installed, nbi):
    res = run(installed, "ansible", "localhost", "-m", "geiserx.genieacs.genieacs_task", "--check",
              "-a", "device_id=nope task_name=reboot", env={"ACS_URL": nbi.url})
    assert res.returncode != 0
    assert "No such device in GenieACS: nope" in res.stdout


def test_bad_credentials_are_explained_and_password_never_printed(installed):
    nbi = MockNBI(username="admin", password="right")
    url = nbi.serve()
    try:
        res = run(installed, "ansible", "localhost", "-vvv", "-m", "geiserx.genieacs.genieacs_device_info",
                  env={"ACS_URL": url, "ACS_USER": "admin", "ACS_PASS": "s3cret-wrong"})
    finally:
        nbi.stop()
    assert res.returncode != 0
    assert "refused the credentials" in res.stdout
    assert "s3cret-wrong" not in res.stdout + res.stderr


def test_unreachable_acs_is_explained(installed):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    res = run(installed, "ansible", "localhost", "-m", "geiserx.genieacs.genieacs_device_info",
              "-a", "retries=0 timeout=3", env={"ACS_URL": f"http://127.0.0.1:{port}"})
    assert res.returncode != 0
    assert "cannot reach GenieACS NBI" in res.stdout


def unwrap(value):
    """ansible-core 2.19+ prints inventory strings as {"__ansible_unsafe": value} in --list."""
    if isinstance(value, dict):
        if set(value) == {"__ansible_unsafe"}:
            return value["__ansible_unsafe"]
        return {k: unwrap(v) for k, v in value.items()}
    if isinstance(value, list):
        return [unwrap(v) for v in value]
    return value


def write_inventory(tmp_path, body: str) -> str:
    path = tmp_path / "fleet.genieacs.yml"
    path.write_text("plugin: geiserx.genieacs.genieacs\n" + body)
    return str(path)


def test_inventory_hosts_groups_and_vars(installed, nbi, tmp_path):
    inv = write_inventory(tmp_path, f"acs_url: {nbi.url}\n")
    res = run(installed, "ansible-inventory", "-i", inv, "--list")
    assert res.returncode == 0, res.stderr
    data = unwrap(json.loads(res.stdout))
    assert sorted(data["genieacs"]["hosts"]) == [
        "202bc1_bm632w_000100", "202bc1_bm632w_000101", "a1b2c3_archer_vr600_sn_7_x"]
    assert "202bc1_bm632w_000100" in data["tag_managed"]["hosts"]
    assert "manufacturer_tp_link" in data and "firmware_0_9_1_3_3" in data and "model_bm632w" in data
    hv = data["_meta"]["hostvars"]["202bc1_bm632w_000100"]
    assert hv["genieacs_id"] == "202BC1-BM632w-000100"
    assert hv["genieacs_manufacturer"] == "Huawei Technologies Co., Ltd."
    assert hv["genieacs_firmware"] == "V100R001IRQC56B017"
    assert hv["ansible_host"] == "10.0.0.1"
    assert hv["ansible_connection"] == "local"
    assert hv["ansible_python_interpreter"] == "auto_silent"


def test_inventory_keeps_devices_whose_hostnames_collide(installed, nbi, tmp_path):
    # Two real IDs that differ only by case sanitize to the same hostname.
    twin = make_device("202BC1", "BM632W", "000100")
    nbi.data["devices"][twin["_id"]] = twin
    inv = write_inventory(tmp_path, f"acs_url: {nbi.url}\n")
    res = run(installed, "ansible-inventory", "-i", inv, "--list")
    assert res.returncode == 0, res.stderr
    data = unwrap(json.loads(res.stdout))
    hosts = data["genieacs"]["hosts"]
    assert len(hosts) == 4
    ids = sorted(data["_meta"]["hostvars"][h]["genieacs_id"] for h in hosts)
    assert "202BC1-BM632W-000100" in ids and "202BC1-BM632w-000100" in ids


def test_inventory_suffix_never_takes_an_existing_hostname(installed, nbi, tmp_path):
    # sha1("202BC1-aB-001")[:8] == "9a19a6d4", so its first suffixed name is already the first device's.
    nbi.data["devices"].clear()
    for oui, pc, serial in (("202BC1", "AB", "001_9a19a6d4"), ("202BC1", "Ab", "001"), ("202BC1", "aB", "001")):
        dev = make_device(oui, pc, serial)
        nbi.data["devices"][dev["_id"]] = dev
    inv = write_inventory(tmp_path, f"acs_url: {nbi.url}\n")
    res = run(installed, "ansible-inventory", "-i", inv, "--list")
    assert res.returncode == 0, res.stderr
    data = unwrap(json.loads(res.stdout))
    hosts = data["genieacs"]["hosts"]
    assert len(hosts) == 3
    assert sorted(data["_meta"]["hostvars"][h]["genieacs_id"] for h in hosts) == sorted(
        ["202BC1-AB-001_9a19a6d4", "202BC1-Ab-001", "202BC1-aB-001"])


def test_inventory_constructed_features(installed, nbi, tmp_path):
    inv = write_inventory(tmp_path, f"""acs_url: {nbi.url}
device_query: {{"_tags": "managed"}}
groups_from: [tags]
parameters: [InternetGatewayDevice.DeviceInfo.UpTime]
keyed_groups:
  - key: genieacs_oui
    prefix: oui
groups:
  huawei: genieacs_manufacturer.startswith('Huawei')
compose:
  uptime: genieacs_parameters['InternetGatewayDevice.DeviceInfo.UpTime']
connection_local: false
""")
    res = run(installed, "ansible-inventory", "-i", inv, "--list")
    assert res.returncode == 0, res.stderr
    data = unwrap(json.loads(res.stdout))
    assert sorted(data["genieacs"]["hosts"]) == ["202bc1_bm632w_000100", "a1b2c3_archer_vr600_sn_7_x"]
    assert data["oui_202BC1"]["hosts"] == ["202bc1_bm632w_000100"]
    assert data["huawei"]["hosts"] == ["202bc1_bm632w_000100"]
    assert str(data["_meta"]["hostvars"]["202bc1_bm632w_000100"]["uptime"]) == "3600"
    assert "manufacturer_tp_link" not in data
    assert "ansible_connection" not in data["_meta"]["hostvars"]["202bc1_bm632w_000100"]


def test_inventory_cache(installed, nbi, tmp_path):
    inv = write_inventory(tmp_path, f"""acs_url: {nbi.url}
cache: true
cache_plugin: ansible.builtin.jsonfile
cache_connection: {tmp_path / 'cache'}
cache_timeout: 300
""")
    assert run(installed, "ansible-inventory", "-i", inv, "--list").returncode == 0
    gets = len(nbi.requests)
    res = run(installed, "ansible-inventory", "-i", inv, "--list")
    assert res.returncode == 0 and len(nbi.requests) == gets
    assert "202bc1_bm632w_000100" in res.stdout


def test_inventory_bad_query_is_explained(installed, nbi, tmp_path):
    inv = write_inventory(tmp_path, f"acs_url: {nbi.url}\ndevice_query: 'not json'\n")
    res = run(installed, "ansible-inventory", "-i", inv, "--list")
    assert "device_query must be a JSON object" in res.stdout + res.stderr
    assert nbi.requests == []


def test_playbook_on_inventory_hosts_runs_locally(installed, nbi, tmp_path):
    """The documented pattern: target devices from the inventory, run the module per device."""
    inv = write_inventory(tmp_path, f"acs_url: {nbi.url}\n")
    pb = tmp_path / "pb.yml"
    pb.write_text("""
- hosts: tag_managed
  gather_facts: false
  tasks:
    - geiserx.genieacs.genieacs_tag:
        acs_url: "{{ lookup('env', 'ACS_URL') }}"
        device_id: "{{ genieacs_id }}"
        tags: [seen]
""")
    res = run(installed, "ansible-playbook", "-i", inv, str(pb), env={"ACS_URL": nbi.url})
    assert res.returncode == 0, res.stdout + res.stderr
    assert "unreachable=0" in res.stdout
    assert "seen" in nbi.data["devices"]["A1B2C3-Archer VR600-SN/7 x"]["_tags"]


def test_docs_render(installed):
    for name in ("genieacs_task", "genieacs_preset", "genieacs_provision", "genieacs_virtual_parameter",
                 "genieacs_tag", "genieacs_file", "genieacs_fault", "genieacs_device_info"):
        res = run(installed, "ansible-doc", f"geiserx.genieacs.{name}")
        assert res.returncode == 0, res.stderr
    assert run(installed, "ansible-doc", "-t", "inventory", "geiserx.genieacs.genieacs").returncode == 0
