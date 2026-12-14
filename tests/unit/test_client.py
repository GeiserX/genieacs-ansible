# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""GenieACSClient against the mock NBI over real HTTP."""

from __future__ import annotations

import socket

import pytest

from ansible_collections.geiserx.genieacs.plugins.module_utils import genieacs_client as gc
from ansible_collections.geiserx.genieacs.plugins.module_utils.genieacs_client import (
    GenieACSAuthError,
    GenieACSClient,
    GenieACSConnectionError,
    GenieACSError,
    GenieACSHTTPError,
    GenieACSNotFoundError,
    redact_url,
)
from mock_nbi import MockNBI


def client(url, **kw):
    kw.setdefault("sleep", lambda _s: None)
    return GenieACSClient(url, **kw)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.parametrize("url", ["", "genieacs:7557", "ftp://x", "http://", "http://user:pw@"])
def test_rejects_bad_urls(url):
    with pytest.raises(GenieACSError, match="acs_url must be"):
        GenieACSClient(url)


def test_bad_url_message_never_shows_password():
    with pytest.raises(GenieACSError) as err:
        GenieACSClient("ftp://admin:s3cret@host")
    assert "s3cret" not in str(err.value)


def test_credentials_in_url_are_used_but_never_kept(nbi_auth_url):
    url = nbi_auth_url.replace("http://", "http://admin:right@")
    c = client(url)
    assert "right" not in c.base_url and "admin" not in c.base_url
    assert len(c.list_devices()) == 3


def test_redact_url():
    assert redact_url("http://u:p@h:7557/x") == "http://h:7557/x"
    assert redact_url("http://h:7557") == "http://h:7557"


def test_list_devices_pages_and_limits(nbi):
    c = client(nbi.url)
    all_ids = [d["_id"] for d in c.list_devices(page_size=1)]
    assert all_ids == sorted(nbi.data["devices"])
    gets = [p for m, p in nbi.requests if m == "GET"]
    assert len(gets) == 4  # 3 full pages of 1, then an empty page
    assert [d["_id"] for d in c.list_devices(limit=2, page_size=1)] == all_ids[:2]


def test_query_and_projection(nbi):
    c = client(nbi.url)
    devs = c.list_devices({"_tags": "managed"}, projection=["_id", "_tags"])
    assert [d["_id"] for d in devs] == ["202BC1-BM632w-000100", "A1B2C3-Archer VR600-SN/7 x"]
    assert set(devs[0]) == {"_id", "_tags"}


def test_ids_with_reserved_characters_are_escaped(nbi):
    c = client(nbi.url)
    odd = "A1B2C3-Archer VR600-SN/7 x"
    c.add_tag(odd, "a/b c?d")
    assert "a/b c?d" in c.get_device(odd)["_tags"]
    assert any("SN%2F7%20x/tags/a%2Fb%20c%3Fd" in p for _m, p in nbi.requests)
    c.remove_tag(odd, "a/b c?d")
    assert "a/b c?d" not in c.get_device(odd)["_tags"]


def test_dots_and_tildes_are_encoded(nbi):
    # GenieACS 1.2.16 answers 404 to a literal "." or "~" in a tag, script or preset route.
    c = client(nbi.url)
    dev = sorted(nbi.data["devices"])[0]
    c.add_tag(dev, "release.1~rc")
    assert "release.1~rc" in c.get_device(dev)["_tags"]
    assert any(p.endswith("/tags/release%2E1%7Erc") for _m, p in nbi.requests)
    c.put_script("provisions", "v1.2", "log(1);")
    assert any(p.endswith("/provisions/v1%2E2") for m, p in nbi.requests if m == "PUT")


def test_get_device_missing_returns_none(nbi):
    assert client(nbi.url).get_device("nope") is None


def test_task_executed_vs_queued(nbi):
    c = client(nbi.url)
    task, executed = c.create_task("202BC1-BM632w-000100", {"name": "reboot"})
    assert executed is True and task["name"] == "reboot"
    _task, executed = c.create_task("202BC1-BM632w-000101", {"name": "reboot"})
    assert executed is False
    _task, executed = c.create_task("202BC1-BM632w-000100", {"name": "reboot"}, connection_request=False)
    assert executed is False
    assert "connection_request" not in nbi.requests[-1][1]


def test_task_on_unknown_device_is_not_found(nbi):
    with pytest.raises(GenieACSNotFoundError, match="No such device") as err:
        client(nbi.url).create_task("nope", {"name": "reboot"})
    assert err.value.status == 404


@pytest.fixture
def nbi_auth_url():
    nbi = MockNBI(username="admin", password="right")
    try:
        yield nbi.serve()
    finally:
        nbi.stop()


def test_auth_error():
    nbi = MockNBI(username="admin", password="right")
    url = nbi.serve()
    try:
        with pytest.raises(GenieACSAuthError, match="refused the credentials"):
            client(url, username="admin", password="wrong").list_devices()
        assert len(client(url, username="admin", password="right").list_devices()) == 3
    finally:
        nbi.stop()


def test_retries_transient_errors_on_reads(nbi):
    sleeps = []
    nbi.fail_next = [503, 502]
    devs = GenieACSClient(nbi.url, retries=2, sleep=sleeps.append).list_devices()
    assert len(devs) == 3
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_retries(nbi):
    nbi.fail_next = [503, 503, 503]
    with pytest.raises(GenieACSHTTPError) as err:
        client(nbi.url, retries=2).list_devices()
    assert err.value.status == 503


def test_never_retries_task_creation(nbi):
    nbi.fail_next = [503]
    with pytest.raises(GenieACSHTTPError):
        client(nbi.url, retries=5).create_task("202BC1-BM632w-000100", {"name": "reboot"})
    assert sum(1 for m, _p in nbi.requests if m == "POST") == 1
    assert not nbi.data["tasks"]


def test_does_not_retry_client_errors(nbi):
    with pytest.raises(GenieACSHTTPError) as err:
        client(nbi.url, retries=3).put_script("provisions", "x", "SYNTAX_ERROR")
    assert err.value.status == 400
    assert "SyntaxError" in str(err.value)
    assert len(nbi.requests) == 1


def test_unreachable_is_a_connection_error():
    url = f"http://127.0.0.1:{free_port()}"
    with pytest.raises(GenieACSConnectionError, match="cannot reach GenieACS NBI"):
        client(url, retries=1, timeout=2).list_devices()


def test_tls_failure_is_explained(monkeypatch):
    def boom(*_a, **_kw):
        raise gc.SSLValidationError("certificate verify failed")

    monkeypatch.setattr(gc, "open_url", boom)
    with pytest.raises(GenieACSConnectionError, match="ca_path"):
        client("https://acs.example.net:7557", retries=3).list_devices()


def test_tls_failure_wrapped_in_urlerror_is_explained(monkeypatch):
    """ansible-core 2.21 raises URLError(reason=SSLCertVerificationError) for a bad certificate."""
    import ssl
    from urllib.error import URLError

    def boom(*_a, **_kw):
        raise URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))

    calls = []
    monkeypatch.setattr(gc, "open_url", lambda *a, **k: calls.append(1) or boom())
    with pytest.raises(GenieACSConnectionError, match="failed TLS verification.*ca_path"):
        client("https://acs.example.net:7557", retries=3).list_devices()
    assert len(calls) == 1  # a certificate problem is not retried


def test_tls_options_reach_open_url(monkeypatch):
    seen = {}

    class Resp:
        def getcode(self):
            return 200

        def read(self):
            return b"[]"

        def close(self):
            pass

    def fake(url, **kw):
        seen.update(kw, url=url)
        return Resp()

    monkeypatch.setattr(gc, "open_url", fake)
    client("https://acs:7557", validate_certs=False, ca_path="/ca.pem", timeout=7).list_devices()
    assert seen["validate_certs"] is False and seen["ca_path"] == "/ca.pem" and seen["timeout"] == 7


def test_non_json_answer_names_the_likely_cause(monkeypatch):
    class Resp:
        def getcode(self):
            return 200

        def read(self):
            return b"<html>GenieACS UI</html>"

        def close(self):
            pass

    monkeypatch.setattr(gc, "open_url", lambda *a, **k: Resp())
    with pytest.raises(GenieACSError, match="not the UI"):
        client("http://acs:3000").list_devices()


def test_task_with_non_json_answer_is_a_clear_error(monkeypatch):
    class Resp:
        def getcode(self):
            return 200

        def read(self):
            return b"<html>GenieACS UI</html>"

        def close(self):
            pass

    monkeypatch.setattr(gc, "open_url", lambda *a, **k: Resp())
    with pytest.raises(GenieACSError, match="not the UI"):
        client("http://acs:3000").create_task("dev", {"name": "reboot"})


def test_negative_limit_means_no_limit(nbi):
    assert len(client(nbi.url).list_devices(limit=-1)) == 3


def test_scripts_presets_files_faults_roundtrip(nbi):
    c = client(nbi.url)
    c.put_script("virtual_parameters", "vp", "return {writable:false,value:['ñ','xsd:string']};")
    assert c.get_script("virtual_parameters", "vp")["script"].endswith("'xsd:string']};")
    assert "ñ" in c.get_script("virtual_parameters", "vp")["script"]
    c.put_preset("p", {"_id": "ignored", "weight": 1})
    assert c.get_preset("p") == {"_id": "p", "weight": 1}
    c.put_file("fw.bin", b"1234", "1 Firmware Upgrade Image", version="2")
    assert c.get_file("fw.bin")["length"] == 4
    c.delete_file("fw.bin")
    assert c.get_file("fw.bin") is None
    faults = c.list_faults({"device": "202BC1-BM632w-000101"})
    assert len(faults) == 2
    c.delete_fault(faults[0]["_id"])
    assert len(c.list_faults()) == 1
