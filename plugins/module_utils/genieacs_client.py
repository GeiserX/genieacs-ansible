# -*- coding: utf-8 -*-

# Copyright: (c) 2026, Sergio Fernandez (@GeiserX)
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
"""HTTP client for the GenieACS NBI REST API (default port 7557).

Every call the collection makes to GenieACS goes through this file. It
imports only the Python standard library and ``ansible.module_utils``.
"""

from __future__ import annotations

import json
import ssl
import time
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlencode, urlsplit, urlunsplit

from ansible.module_utils.urls import SSLValidationError, open_url

__all__ = [
    "GenieACSAuthError",
    "GenieACSClient",
    "GenieACSConnectionError",
    "GenieACSError",
    "GenieACSHTTPError",
    "GenieACSNotFoundError",
]

# HTTP status codes worth retrying: the server or a proxy in front of it is
# overloaded or restarting. Anything else is an answer, not a hiccup.
RETRY_STATUSES = frozenset((429, 502, 503, 504))
MAX_ERROR_BODY = 300
DEFAULT_PAGE_SIZE = 1000


class GenieACSError(Exception):
    """Base class for every error the client raises."""

    def __init__(self, msg: str, status: int | None = None, body: str = ""):
        super().__init__(msg)
        self.status = status
        self.body = body


class GenieACSConnectionError(GenieACSError):
    """The NBI could not be reached: DNS, refused connection, timeout or TLS."""


class GenieACSHTTPError(GenieACSError):
    """The NBI answered with an HTTP error status."""


class GenieACSAuthError(GenieACSHTTPError):
    """The NBI refused the credentials (401 or 403)."""


class GenieACSNotFoundError(GenieACSHTTPError):
    """The NBI answered 404, for example for an unknown device."""


def redact_url(url: str) -> str:
    """Drop any ``user:password@`` part so a URL is safe to print."""
    parts = urlsplit(url)
    if "@" not in parts.netloc:
        return url
    return urlunsplit(parts._replace(netloc=parts.netloc.rsplit("@", 1)[1]))


def _segment(value: str) -> str:
    """Escape one path segment. IDs may hold ``/``, ``?``, ``#``, spaces or ``:``.

    GenieACS 1.2 routes accept only letters, digits, ``-``, ``_`` and ``%`` in an ID
    segment, so ``.`` and ``~`` (left alone by ``quote``) are encoded too.
    """
    return quote(str(value), safe="").replace(".", "%2E").replace("~", "%7E")


class GenieACSClient:
    """Small HTTP client for the GenieACS NBI.

    ``retries`` applies only to idempotent requests (GET, PUT, DELETE and
    tag changes). Creating a task is never retried, so a flaky network can
    never queue the same reboot twice.
    """

    def __init__(self, base_url: str, username: str = "", password: str = "",
                 timeout: int = 30, validate_certs: bool = True, ca_path: str | None = None,
                 retries: int = 0, retry_delay: float = 1.0, sleep=time.sleep):
        parts = urlsplit(base_url or "")
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise GenieACSError(
                f"acs_url must be an http:// or https:// URL with a host, got '{redact_url(base_url or '')}'"
            )
        # Credentials inside acs_url become the defaults for username and password,
        # and never stay in the URL, so no error message can print them.
        if parts.username is not None and not username:
            username = unquote(parts.username)
        if parts.password is not None and not password:
            password = unquote(parts.password)
        self.base_url = redact_url(base_url).rstrip("/")
        self.timeout = timeout
        self.validate_certs = validate_certs
        self.ca_path = ca_path or None
        self.retries = max(0, int(retries))
        self.retry_delay = retry_delay
        self._sleep = sleep
        self._username = username or ""
        self._password = password or ""

    # ── Transport ───────────────────────────────────────────
    def request(self, method: str, path: str, query: dict | None = None, data: bytes | None = None,
                content_type: str = "application/json", extra_headers: dict | None = None,
                idempotent: bool | None = None) -> tuple[int, bytes]:
        """Send one request and return ``(status, body)``. Raises GenieACSError."""
        url = self.base_url + path
        if query:
            url += "?" + urlencode(query)
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = content_type
        if extra_headers:
            headers.update(extra_headers)
        if idempotent is None:
            idempotent = method != "POST"
        attempts = 1 + (self.retries if idempotent else 0)
        label = f"{method} {redact_url(self.base_url)}{path}"

        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                resp = open_url(
                    url, data=data, method=method, headers=headers,
                    url_username=self._username or None,
                    url_password=self._password or None,
                    force_basic_auth=bool(self._username),
                    timeout=self.timeout,
                    validate_certs=self.validate_certs,
                    ca_path=self.ca_path,
                    follow_redirects="safe",
                )
                try:
                    return resp.getcode(), resp.read()
                finally:
                    resp.close()
            except HTTPError as exc:
                body = _read_error_body(exc)
                if exc.code in RETRY_STATUSES and not last:
                    self._backoff(attempt)
                    continue
                raise _http_error(label, exc.code, body) from None
            except SSLValidationError as exc:
                raise _tls_error(label, exc) from None
            except Exception as exc:  # URLError, socket timeout, ConnectionError...
                reason = getattr(exc, "reason", None) or exc
                if isinstance(reason, ssl.SSLError):
                    raise _tls_error(label, reason) from None
                if not last:
                    self._backoff(attempt)
                    continue
                raise GenieACSConnectionError(
                    f"{label} failed: cannot reach GenieACS NBI ({reason}). "
                    "Check acs_url and that the NBI port (7557 by default) is reachable from the controller."
                ) from None
        raise AssertionError("unreachable")  # pragma: no cover

    def _backoff(self, attempt: int) -> None:
        self._sleep(min(self.retry_delay * (2 ** attempt), 30))

    def _get_json(self, path: str, query: dict | None = None):
        _status, raw = self.request("GET", path, query=query)
        if not raw:
            return []
        try:
            return json.loads(raw)
        except ValueError:
            raise GenieACSError(
                f"GET {path}: the server did not answer with JSON. Is acs_url the NBI port (7557), not the UI (3000)?"
            ) from None

    def find(self, collection: str, query: dict | str | None = None, projection: list | str | None = None,
             sort: dict | None = None, limit: int = 0, page_size: int = DEFAULT_PAGE_SIZE) -> list[dict]:
        """Read a whole NBI collection, page by page.

        ``limit`` caps the total (0 means everything). Pages are sorted by
        ``_id`` unless ``sort`` says otherwise, so ``skip`` stays stable.
        """
        params: dict[str, str] = {}
        if query:
            params["query"] = query if isinstance(query, str) else json.dumps(query)
        if projection:
            params["projection"] = projection if isinstance(projection, str) else ",".join(projection)
        params["sort"] = json.dumps(sort or {"_id": 1})
        page_size = max(1, int(page_size or DEFAULT_PAGE_SIZE))
        limit = max(0, int(limit or 0))
        results: list[dict] = []
        while True:
            want = page_size if not limit else min(page_size, limit - len(results))
            page = self._get_json(f"/{collection}", dict(params, skip=str(len(results)), limit=str(want)))
            if not isinstance(page, list):
                raise GenieACSError(f"GET /{collection}: expected a JSON list, got {type(page).__name__}")
            results.extend(page)
            if len(page) < want or (limit and len(results) >= limit):
                return results

    def find_one(self, collection: str, _id: str, projection: list | str | None = None) -> dict | None:
        found = self.find(collection, {"_id": _id}, projection=projection, limit=1)
        return found[0] if found else None

    # ── Devices ─────────────────────────────────────────────
    def list_devices(self, query: dict | str | None = None, projection: list | str | None = None,
                     limit: int = 0, page_size: int = DEFAULT_PAGE_SIZE) -> list[dict]:
        return self.find("devices", query, projection=projection, limit=limit, page_size=page_size)

    def get_device(self, device_id: str, projection: list | str | None = None) -> dict | None:
        return self.find_one("devices", device_id, projection=projection)

    def add_tag(self, device_id: str, tag: str) -> None:
        self.request("POST", f"/devices/{_segment(device_id)}/tags/{_segment(tag)}", idempotent=True)

    def remove_tag(self, device_id: str, tag: str) -> None:
        self.request("DELETE", f"/devices/{_segment(device_id)}/tags/{_segment(tag)}")

    # ── Tasks ───────────────────────────────────────────────
    def create_task(self, device_id: str, task: dict, timeout_ms: int = 3000,
                    connection_request: bool = True) -> tuple[dict, bool]:
        """Queue a task. Returns ``(task, executed)``.

        ``executed`` is True when GenieACS answered 200: the device came online
        and ran the task within ``timeout_ms``. A 202 means the task is queued
        and runs at the device's next inform.
        """
        params = {"timeout": str(timeout_ms)}
        if connection_request:
            params["connection_request"] = ""
        status, raw = self.request("POST", f"/devices/{_segment(device_id)}/tasks",
                                   query=params, data=json.dumps(task).encode())
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            raise GenieACSError(
                f"POST /devices/{device_id}/tasks: the server did not answer with JSON. "
                "Is acs_url the NBI (port 7557 by default), not the UI?"
            ) from None
        return body, status == 200

    def list_tasks(self, query: dict | str | None = None) -> list[dict]:
        """Tasks still queued in GenieACS (a task leaves the queue once the device runs it)."""
        return self.find("tasks", query)

    # ── Presets ─────────────────────────────────────────────
    def get_preset(self, name: str) -> dict | None:
        return self.find_one("presets", name)

    def put_preset(self, name: str, preset: dict) -> None:
        body = {k: v for k, v in preset.items() if k != "_id"}
        self.request("PUT", f"/presets/{_segment(name)}", data=json.dumps(body).encode())

    def delete_preset(self, name: str) -> None:
        self.request("DELETE", f"/presets/{_segment(name)}")

    # ── Provisions and virtual parameters (plain-text scripts) ──
    def get_script(self, collection: str, name: str) -> dict | None:
        return self.find_one(collection, name)

    def put_script(self, collection: str, name: str, script: str) -> None:
        self.request("PUT", f"/{collection}/{_segment(name)}", data=script.encode("utf-8"),
                     content_type="text/plain; charset=utf-8")

    def delete_script(self, collection: str, name: str) -> None:
        self.request("DELETE", f"/{collection}/{_segment(name)}")

    # ── Files ───────────────────────────────────────────────
    def get_file(self, name: str) -> dict | None:
        return self.find_one("files", name)

    def put_file(self, name: str, data: bytes, file_type: str, oui: str = "",
                 product_class: str = "", version: str = "") -> None:
        headers = {"fileType": file_type, "oui": oui, "productClass": product_class, "version": version}
        self.request("PUT", f"/files/{_segment(name)}", data=data,
                     content_type="application/octet-stream", extra_headers=headers)

    def delete_file(self, name: str) -> None:
        self.request("DELETE", f"/files/{_segment(name)}")

    # ── Faults ──────────────────────────────────────────────
    def list_faults(self, query: dict | str | None = None) -> list[dict]:
        return self.find("faults", query)

    def delete_fault(self, fault_id: str) -> None:
        self.request("DELETE", f"/faults/{_segment(fault_id)}")


def _read_error_body(exc: HTTPError) -> str:
    try:
        raw = exc.read() or b""
    except Exception:
        raw = b""
    finally:
        try:
            exc.close()
        except Exception:
            pass
    text = raw.decode("utf-8", "replace").strip()
    return text[:MAX_ERROR_BODY]


def _tls_error(label: str, exc) -> GenieACSConnectionError:
    return GenieACSConnectionError(
        f"{label} failed TLS verification ({exc}). Set ca_path to the CA bundle that signed the"
        " NBI certificate, or validate_certs to false for a lab instance."
    )


def _http_error(label: str, status: int, body: str) -> GenieACSHTTPError:
    detail = f": {body}" if body else ""
    if status in (401, 403):
        return GenieACSAuthError(
            f"{label} failed: HTTP {status}, the NBI refused the credentials. Check acs_username and acs_password.",
            status, body,
        )
    if status == 404:
        return GenieACSNotFoundError(f"{label} failed: HTTP 404{detail}", status, body)
    return GenieACSHTTPError(f"{label} failed: HTTP {status}{detail}", status, body)
