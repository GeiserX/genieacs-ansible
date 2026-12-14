# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""In-memory stand-in for the GenieACS NBI, for tests.

It answers the way GenieACS 1.2.16 does for the calls this collection makes
(checked against a real instance): JSON lists for GET, 200 for a task the
device ran and 202 for a queued one, 404 "No such device", 400 for a script
with a syntax error, and DELETE that succeeds on a missing item.

Run it on its own with ``python tests/mock_nbi.py --port 7557``.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
from urllib.parse import parse_qs, unquote, urlsplit

COLLECTIONS = ("devices", "presets", "provisions", "virtual_parameters", "files", "faults", "tasks")


def _param(value, ts="2026-12-14T12:00:00.000Z", typ="xsd:string"):
    return {"_object": False, "_timestamp": ts, "_type": typ, "_value": value}


def make_device(oui, product_class, serial, manufacturer="Huawei Technologies Co., Ltd.",
                firmware="V100R001IRQC56B017", ip="10.0.0.1", tags=None, tr181=False):
    """A device document shaped like the ones GenieACS 1.2 returns."""
    root = "Device" if tr181 else "InternetGatewayDevice"
    doc = {
        "_id": f"{oui}-{product_class}-{serial}",
        "_deviceId": {"_Manufacturer": manufacturer, "_OUI": oui,
                      "_ProductClass": product_class, "_SerialNumber": serial},
        "_lastInform": "2026-12-14T12:49:10.281Z",
        "_registered": "2026-12-01T09:00:00.000Z",
        root: {
            "DeviceInfo": {
                "SoftwareVersion": _param(firmware),
                "HardwareVersion": _param("1.0"),
                "UpTime": _param(3600, typ="xsd:unsignedInt"),
            },
            "ManagementServer": {"ConnectionRequestURL": _param(f"http://{ip}:7547/")},
        },
    }
    if tags:
        doc["_tags"] = list(tags)
    return doc


def default_seed() -> dict:
    return {
        "devices": [
            make_device("202BC1", "BM632w", "000100", tags=["managed"]),
            make_device("202BC1", "BM632w", "000101", ip="10.0.0.2", firmware="V100R002"),
            make_device("A1B2C3", "Archer VR600", "SN/7 x", manufacturer="TP-Link",
                        firmware="0.9.1 3.3", ip="10.0.0.3", tags=["managed", "canary"], tr181=True),
        ],
        "faults": [
            {"_id": "202BC1-BM632w-000101:default", "device": "202BC1-BM632w-000101",
             "channel": "default", "code": "cwmp.9002", "message": "Internal error",
             "detail": None, "retries": 3, "timestamp": "2026-12-14T12:50:31.716Z"},
            {"_id": "202BC1-BM632w-000101:task", "device": "202BC1-BM632w-000101",
             "channel": "task", "code": "cwmp.9005", "message": "Invalid parameter name",
             "detail": None, "retries": 0, "timestamp": "2026-12-14T12:51:00.000Z"},
        ],
        "online": ["202BC1-BM632w-000100"],
    }


def _get_path(doc, path):
    cur = doc
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


SEGMENT_RE = re.compile(r"[a-zA-Z0-9\-_%]+")


def matches(doc: dict, query: dict) -> bool:
    for key, want in query.items():
        have = _get_path(doc, key)
        if isinstance(want, dict) and "$in" in want:
            if have not in want["$in"]:
                return False
        elif isinstance(have, list) and not isinstance(want, list):
            if want not in have:
                return False
        elif have != want:
            return False
    return True


def project(doc: dict, fields: list[str]) -> dict:
    out: dict = {"_id": doc["_id"]}
    for field in fields:
        value = _get_path(doc, field)
        if value is None:
            continue
        cur = out
        keys = field.split(".")
        for key in keys[:-1]:
            cur = cur.setdefault(key, {})
        cur[keys[-1]] = copy.deepcopy(value)
    return out


class MockNBI:
    """Holds the state; ``serve()`` starts it on a thread and returns the base URL."""

    def __init__(self, seed: dict | None = None, username: str = "", password: str = ""):
        seed = copy.deepcopy(seed or default_seed())
        self.data = {c: {d["_id"]: d for d in seed.get(c, [])} for c in COLLECTIONS}
        self.online = set(seed.get("online", []))
        self.username = username
        self.password = password
        self.fail_next: list[int] = []
        self.requests: list[tuple[str, str]] = []
        self.task_seq = 0
        self.lock = threading.Lock()
        self.server: ThreadingHTTPServer | None = None

    def serve(self, host: str = "127.0.0.1", port: int = 0) -> str:
        nbi = self

        class Handler(_Handler):
            state = nbi

        self.server = ThreadingHTTPServer((host, port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://{host}:{self.server.server_address[1]}"

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()


class _Handler(BaseHTTPRequestHandler):
    state: MockNBI

    def log_message(self, *args):  # keep test output quiet
        pass

    def _send(self, status: int, body=b"", content_type="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode() if content_type == "application/json" else str(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _text(self, status: int, text: str):
        self._send(status, text.encode(), "text/plain")

    def _authorized(self) -> bool:
        st = self.state
        if not st.username:
            return True
        want = base64.b64encode(f"{st.username}:{st.password}".encode()).decode()
        return self.headers.get("Authorization") == f"Basic {want}"

    def _body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _dispatch(self, method: str):
        st = self.state
        url = urlsplit(self.path)
        raw_parts = url.path.strip("/").split("/")
        parts = [unquote(p) for p in raw_parts]
        qs = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        body = self._body()
        with st.lock:
            st.requests.append((method, self.path))
            if st.fail_next:
                return self._text(st.fail_next.pop(0), "Service Unavailable")
            if not self._authorized():
                return self._text(401, "Unauthorized")
            if not parts or parts[0] not in COLLECTIONS:
                return self._text(404, "Not Found")
            coll = parts[0]
            store = st.data[coll]
            # GenieACS 1.2.16 routes match ID segments with [a-zA-Z0-9\-_%]+ (files allow more),
            # so a literal "." or "~" in a preset, script, tag or device ID answers 404.
            if coll != "files" and any(not SEGMENT_RE.fullmatch(p) for p in raw_parts[1:]):
                return self._text(404, "Not Found")

            if method == "GET" and len(parts) == 1:
                return self._list(store, qs)
            if coll == "devices" and len(parts) >= 3:
                return self._device_sub(method, parts, qs, body)
            if len(parts) != 2:
                return self._text(404, "Not Found")
            name = parts[1]
            if method == "DELETE":
                store.pop(name, None)
                return self._send(200, b"")
            if method == "PUT":
                return self._put(coll, store, name, body)
            return self._text(405, "Method Not Allowed")

    def _list(self, store: dict, qs: dict):
        try:
            query = json.loads(qs["query"]) if qs.get("query") else {}
        except ValueError as exc:
            return self._text(400, f"SyntaxError: {exc}")
        docs = [d for d in store.values() if matches(d, query)]
        sort = json.loads(qs["sort"]) if qs.get("sort") else {}
        for key, direction in reversed(list(sort.items())):
            docs.sort(key=lambda d: str(_get_path(d, key)), reverse=direction < 0)
        skip = int(qs.get("skip") or 0)
        limit = int(qs.get("limit") or 0)
        docs = docs[skip:skip + limit] if limit else docs[skip:]
        if qs.get("projection"):
            fields = qs["projection"].split(",")
            docs = [project(d, fields) for d in docs]
        return self._send(200, docs)

    def _put(self, coll: str, store: dict, name: str, body: bytes):
        if coll == "presets":
            doc = json.loads(body or b"{}")
            doc["_id"] = name
            store[name] = doc
            return self._send(200, b"")
        if coll in ("provisions", "virtual_parameters"):
            script = body.decode("utf-8")
            if "SYNTAX_ERROR" in script:
                return self._text(400, "SyntaxError: Unexpected identifier 'SYNTAX_ERROR'")
            store[name] = {"_id": name, "script": script}
            return self._send(200, b"")
        if coll == "files":
            h = self.headers
            store[name] = {
                "_id": name, "filename": name, "length": len(body), "chunkSize": 261120,
                "uploadDate": "2026-12-14T12:50:24.056Z",
                "metadata": {"fileType": h.get("fileType", ""), "oui": h.get("oui", ""),
                             "productClass": h.get("productClass", ""), "version": h.get("version", "")},
            }
            return self._send(201, b"")
        return self._text(405, "Method Not Allowed")

    def _device_sub(self, method: str, parts: list, qs: dict, body: bytes):
        st = self.state
        device = st.data["devices"].get(parts[1])
        if device is None:
            return self._text(404, "No such device")
        if parts[2] == "tags" and len(parts) == 4:
            tags = device.setdefault("_tags", [])
            if method == "POST" and parts[3] not in tags:
                tags.append(parts[3])
            elif method == "DELETE" and parts[3] in tags:
                tags.remove(parts[3])
            return self._send(200, b"")
        if parts[2] == "tasks" and method == "POST" and len(parts) == 3:
            task = json.loads(body or b"{}")
            st.task_seq += 1
            task.update(device=parts[1], timestamp="2026-12-14T12:50:24.111Z", _id=f"task{st.task_seq:04d}")
            ran = "connection_request" in qs and parts[1] in st.online
            if not ran:
                st.data["tasks"][task["_id"]] = task
            return self._send(200 if ran else 202, task)
        return self._text(404, "Not Found")

    def do_GET(self):
        self._dispatch("GET")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7557)
    parser.add_argument("--username", default="")
    parser.add_argument("--password", default="")
    args = parser.parse_args()
    nbi = MockNBI(username=args.username, password=args.password)
    print(nbi.serve(args.host, args.port), flush=True)
    threading.Event().wait()


if __name__ == "__main__":
    main()
