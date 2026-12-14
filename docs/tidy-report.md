# Tidy report: 1.0.0

Audit of `geiserx.genieacs` 0.1.1 and the changes that make 1.0.0. Every finding was checked against a
real GenieACS 1.2.16.9 with three simulated CPEs (genieacs-sim), not only against the docs.

## Baseline (0.1.1)

- Three modules (`genieacs_preset`, `genieacs_provision`, `genieacs_task`), one inventory plugin, one
  HTTP client.
- No tests. CI ran flake8, built the tarball and ran `ansible-test sanity`.
- `meta/runtime.yml` declared ansible-core 2.14. No action group.
- No `--diff` support. Check mode on `genieacs_task` always reported success.

## Findings

Severity: blocker means the documented use did not work at all; major means a wrong result or a safety
gap; minor means friction.

| # | Severity | Finding | Fix in 1.0.0 |
|---|---|---|---|
| 1 | Blocker | The inventory read a `summary` field that GenieACS never returns. Every host variable except the ID and tags was empty, and no manufacturer, model or firmware group was built. | Read `_deviceId`, `_lastInform`, `_registered` and the TR-098 or TR-181 `DeviceInfo` tree. |
| 2 | Blocker | A play on inventory hosts (`hosts: tag_managed`, as the docs showed) tried to SSH into each CPE. | The `genieacs` group gets `ansible_connection=local` and `ansible_python_interpreter=auto_silent`. `connection_local: false` turns it off. |
| 3 | Major | `genieacs_task` sent an empty task when `parameter_values`, `parameter_names`, `file_id` or `object_name` was missing. | `required_if` with no defaults on those options. An empty default counts as set, so the defaults had to go. |
| 4 | Major | `genieacs_preset` replaced the whole document on update, so it removed `channel`, `schedule` and fields set in the UI. | Unset options stay unmanaged. A JSON precondition is compared by value. |
| 5 | Major | No `--diff` anywhere. Reviewing a change before it reaches the fleet was not possible. | Diff on presets, provisions, virtual parameters, files and tags. Check mode on every module. |
| 6 | Minor | IDs were escaped with `quote(..., safe="")`, which is right, but nothing tested it. | Kept in one helper for every path segment. A unit test sends IDs with `/`, `%`, `#`, `?` and spaces over real HTTP. |
| 7 | Major | No TLS options, and the modules had no `timeout`. An NBI behind a private CA could not be reached. | `timeout`, `validate_certs` (default true), `ca_path` and `retries` on every module and on the inventory. |
| 8 | Major | Errors did not say what went wrong. A TLS failure looked like a connection error, and a 401 gave no hint. | Error classes in the client. Messages name the cause (credentials, TLS and `ca_path`, unreachable host). The HTTP `status` is returned. |
| 9 | Major | A rerun of a firmware rollout queued a second download task each time. | `skip_if_queued` on `genieacs_task`. |
| 10 | Minor | Retries did not exist. When they are added, a retried task POST could reboot a device twice. | Retries only for GET, PUT and DELETE. A unit test proves a POST is sent once. |
| 11 | Minor | A doc block with an unquoted `: ` is invalid YAML. `ansible-inventory` then gives an empty inventory with exit code 0. | Quoted every such line. A guard test parses every `DOCUMENTATION`, `EXAMPLES` and `RETURN` block. |
| 12 | Minor | The `weight` docs said the lower weight wins. GenieACS applies the higher one. | Docs fixed. |
| 13 | Minor | The inventory fetched the whole fleet in one response, capped only by `limit`. | The client pages with `skip`, `limit` and `sort=_id`. The inventory takes `page_size`. |

## New modules

Each one uses the shared argument spec and doc fragment, supports check mode, and is in the action group.

- `genieacs_virtual_parameter`: virtual parameter scripts, with diff. Shares its logic with
  `genieacs_provision` in `module_utils/genieacs_script.py`.
- `genieacs_file`: upload and delete firmware or configuration files, with metadata. Idempotent on name,
  size and metadata.
- `genieacs_tag`: add or remove tags on one device or on every device that matches a query.
- `genieacs_fault`: list and clear faults by device, code or query.
- `genieacs_device_info`: read devices and any parameter, with the same summary as the inventory.

## Guards in CI

- Unit tests: the client over a real local HTTP server, the pure logic, and repo guards (doc YAML parses,
  imports stay on the stdlib and `ansible.module_utils` allowlist, `acs_password` stays `no_log`, every
  module is in the action group, `README.md` and `docs/usage.md`).
- Integration tests: build the tarball, install it into an empty collections path, and drive
  `ansible-playbook` and `ansible-inventory` against `tests/mock_nbi.py`.
- Both run on ansible-core 2.16 (the declared minimum) and 2.21.
- `ansible-test sanity` runs on the installed collection, so the `.beads` hook scripts that never ship do
  not fail the `shebang` test.

Each guard was proved able to fail. Weakening the ID escaping, retrying task POSTs, and going back to the
`summary` lookup each turned its own test red. A broken doc block turned the docs guard red.

## Not changed

- No third-party Python dependency. HTTP still goes through `ansible.module_utils.urls.open_url`.
- The Galaxy namespace and the release workflow.
- `plugins/modules` and `plugins/module_utils` import only the stdlib and `ansible.module_utils.*`, so
  they stay dual-licensable.
