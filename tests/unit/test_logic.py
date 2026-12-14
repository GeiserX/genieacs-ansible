# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure logic: device summary, query parsing, and each module's planning step."""

from __future__ import annotations

import pytest

from ansible_collections.geiserx.genieacs.plugins.inventory.genieacs import _safe_group
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_common import (
    device_summary,
    json_equal,
    param_value,
    parse_query,
)
from ansible_collections.geiserx.genieacs.plugins.modules.genieacs_fault import build_query
from ansible_collections.geiserx.genieacs.plugins.modules.genieacs_file import describe
from ansible_collections.geiserx.genieacs.plugins.modules.genieacs_preset import desired_preset
from ansible_collections.geiserx.genieacs.plugins.modules.genieacs_tag import plan
from ansible_collections.geiserx.genieacs.plugins.modules.genieacs_task import build_task, same_task
from mock_nbi import make_device

# A device exactly as GenieACS 1.2.16.9 returned it for genieacs-sim (trimmed).
REAL_DEVICE = {
    "_id": "202BC1-BM632w-000100",
    "_deviceId": {"_Manufacturer": "Huawei Technologies Co., Ltd.", "_OUI": "202BC1",
                  "_ProductClass": "BM632w", "_SerialNumber": "000100"},
    "_lastInform": "2026-12-14T12:49:10.281Z",
    "_registered": "2026-12-14T12:49:10.281Z",
    "InternetGatewayDevice": {
        "DeviceInfo": {"SoftwareVersion": {"_object": False, "_timestamp": "2026-12-14T12:49:10.282Z",
                                           "_type": "xsd:string", "_value": "V100R001IRQC56B017"}},
        "ManagementServer": {"ConnectionRequestURL": {"_value": "http://172.21.0.4:55305/"}},
    },
}


def test_summary_of_a_real_genieacs_device():
    s = device_summary(REAL_DEVICE)
    assert s["manufacturer"] == "Huawei Technologies Co., Ltd."
    assert s["model"] == "BM632w"
    assert s["serial"] == "000100"
    assert s["firmware"] == "V100R001IRQC56B017"
    assert s["last_inform"] == "2026-12-14T12:49:10.281Z"
    assert s["ip"] == "172.21.0.4"
    assert s["tags"] == []


def test_summary_of_a_tr181_device():
    s = device_summary(make_device("A1", "X", "1", firmware="9.9", ip="192.0.2.1", tr181=True))
    assert (s["firmware"], s["hardware"], s["ip"]) == ("9.9", "1.0", "192.0.2.1")


def test_summary_falls_back_to_legacy_summary_object():
    legacy = {"manufacturer": "TP-Link", "softwareVersion": {"_value": "1.2"}, "ip": "10.1.1.1"}
    s = device_summary({"_id": "x", "summary": legacy})
    assert (s["manufacturer"], s["firmware"], s["ip"]) == ("TP-Link", "1.2", "10.1.1.1")


def test_param_value():
    assert param_value(REAL_DEVICE, "InternetGatewayDevice.DeviceInfo.SoftwareVersion") == "V100R001IRQC56B017"
    assert param_value(REAL_DEVICE, "InternetGatewayDevice.Nope.X") is None


@pytest.mark.parametrize("value,expected", [
    ("", None), (None, None), ({}, None),
    ('{"_tags":"managed"}', {"_tags": "managed"}),
    ({"_tags": "managed"}, {"_tags": "managed"}),
])
def test_parse_query(value, expected):
    assert parse_query(value) == expected


@pytest.mark.parametrize("value", ["not json", "[1,2]", '"str"', [1, 2], 123, True])
def test_parse_query_rejects(value):
    with pytest.raises(ValueError, match="JSON object"):
        parse_query(value)


def test_safe_group():
    assert _safe_group("A1B2C3-Archer VR600-SN/7 x") == "a1b2c3_archer_vr600_sn_7_x"
    assert _safe_group("---") == ""


def preset_params(**kw):
    base = dict(precondition="", events={}, provisions=None, configurations=None, weight=0,
                channel=None, schedule=None)
    base.update(kw)
    return base


def test_preset_from_provisions():
    p = desired_preset(preset_params(provisions=[["a", "1"], ["b"]]), None)
    assert p["configurations"] == [{"type": "provision", "name": "a", "args": ["1"]},
                                   {"type": "provision", "name": "b", "args": []}]


def test_preset_keeps_unmanaged_fields_and_json_spelling():
    existing = {"_id": "p", "precondition": '{ "_tags" : "managed" }', "events": {}, "configurations": [],
                "weight": 0, "channel": "ui-set", "schedule": ""}
    p = desired_preset(preset_params(precondition={"_tags": "managed"}), existing)
    assert p["channel"] == "ui-set"
    assert p["precondition"] == existing["precondition"]
    assert p == {k: v for k, v in existing.items() if k != "_id"}


def test_preset_change_from_true_to_one_is_a_change():
    existing = {"_id": "p", "precondition": '{"X": true}', "events": {}, "configurations": [],
                "weight": 0}
    p = desired_preset(preset_params(precondition={"X": 1}), existing)
    assert p["precondition"] == '{"X":1}'
    assert json_equal({"a": True}, {"a": True}) and not json_equal({"a": True}, {"a": 1})
    assert json_equal({"a": 1, "b": 2}, {"b": 2, "a": 1})
    # GenieACS returns 1.0 as 1: the same JSON number.
    assert json_equal({"args": [1.0]}, {"args": [1]}) and not json_equal([1.5], [1])
    assert not json_equal({"a": 1}, {"a": 1, "b": None}) and not json_equal("1", 1)


def test_preset_manages_channel_when_set():
    p = desired_preset(preset_params(channel="c2"), {"_id": "p", "channel": "c1"})
    assert p["channel"] == "c2"


def test_preset_expression_precondition_is_text():
    p = desired_preset(preset_params(precondition='DeviceID.ProductClass = "BM632w"'), None)
    assert p["precondition"] == 'DeviceID.ProductClass = "BM632w"'


def task_params(**kw):
    base = dict(task_name="reboot", parameter_names=[], parameter_values=[], object_name="",
                file_id="", file_type=None, target_file_name=None)
    base.update(kw)
    return base


def test_build_task():
    assert build_task(task_params()) == {"name": "reboot"}
    assert build_task(task_params(task_name="download", file_id="f", file_type="1 Firmware Upgrade Image")) == {
        "name": "download", "file": "f", "fileType": "1 Firmware Upgrade Image"}
    assert build_task(task_params(task_name="refreshObject", object_name="X.")) == {
        "name": "refreshObject", "objectName": "X."}


def test_same_task():
    task = {"name": "download", "file": "fw.bin"}
    assert same_task({"_id": "1", "device": "d", "name": "download", "file": "fw.bin", "timestamp": "t"}, task)
    assert not same_task({"name": "download", "file": "old.bin"}, task)
    assert not same_task({"name": "download"}, task)
    spv = {"name": "setParameterValues", "parameterValues": [["X", 1, "xsd:string"]]}
    assert not same_task({"name": "setParameterValues", "parameterValues": [["X", True, "xsd:string"]]}, spv)
    assert same_task(dict(spv, _id="1"), spv)
    dl = {"name": "download", "file": "fw.bin", "fileType": "1 Firmware Upgrade Image"}
    # A queued download with a different target is not the same task.
    assert not same_task(dict(dl, targetFileName="other.bin", _id="1", timestamp="t"), dl)
    assert same_task(dict(dl, _id="1", device="d", timestamp="t", retries=1, fault={"code": "x"}), dl)


def test_tag_plan():
    assert plan(["a"], ["a", "b", "b"], "present", False) == (["b"], [])
    assert plan(["a", "c"], ["b"], "present", True) == (["b"], ["a", "c"])
    assert plan(["a", "c"], ["c", "z"], "absent", False) == ([], ["c"])
    assert plan(["a"], ["a"], "present", False) == ([], [])
    assert plan(["a", "b"], ["a", "a"], "absent", False) == ([], ["a"])


def test_fault_query():
    assert build_query(dict(query=None, fault_id=None, device_id="d", channel="task")) == {
        "device": "d", "channel": "task"}
    assert build_query(dict(query='{"code":"cwmp.9002"}', fault_id=None, device_id=None, channel=None)) == {
        "code": "cwmp.9002"}


def fault_params(**kw):
    base = dict(query=None, fault_id=None, device_id=None, channel=None)
    base.update(kw)
    return base


@pytest.mark.parametrize("kw", [dict(device_id=""), dict(fault_id=""), dict(channel=""), dict(query="")])
def test_fault_query_refuses_an_empty_filter(kw):
    # An empty string would match every fault in the fleet.
    with pytest.raises(ValueError):
        build_query(fault_params(**kw))


@pytest.mark.parametrize("query", [{}, "{}"])
def test_fault_query_allows_clearing_all_on_purpose(query):
    assert build_query(fault_params(query=query)) == {}


def test_file_describe():
    assert describe(None) == {}
    assert describe({"length": 3, "metadata": {"fileType": "1 Firmware Upgrade Image"}}) == {
        "length": 3, "fileType": "1 Firmware Upgrade Image", "oui": "", "productClass": "", "version": ""}
