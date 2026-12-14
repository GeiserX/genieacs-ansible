# Changelog

All notable changes to the `geiserx.genieacs` collection.

## 1.0.0 (2026-12-14)

A major release. The upgrade steps are in [UPGRADING.md](UPGRADING.md#100).

### Fixed

- The inventory plugin now reads the fields GenieACS actually stores (`_deviceId`, `_lastInform` and the
  TR-098 or TR-181 `DeviceInfo` tree). Against a real GenieACS, 0.1 left every host variable empty and
  built no manufacturer, model or firmware groups.
- Plays that target inventory devices now work: the `genieacs` group gets `ansible_connection=local`
  (and `ansible_python_interpreter=auto_silent`, so there is no interpreter warning per CPE), so Ansible
  no longer tries to SSH into each CPE.
- `genieacs_task` fails on missing task values instead of sending an empty task, and its check mode
  checks that the device exists.
- `genieacs_preset` no longer removes `channel`, `schedule` or other fields it does not manage when it
  updates a preset. A JSON precondition is compared by value, so a reordered query is not a change.

### Added

- New modules: `genieacs_virtual_parameter`, `genieacs_file`, `genieacs_tag`, `genieacs_fault` and
  `genieacs_device_info`.
- `--diff` for presets, provisions, virtual parameters, files and tags. Every module supports check mode.
- The `geiserx.genieacs.genieacs` action group, so `module_defaults` sets the connection once.
- Connection options on every module and the inventory: `validate_certs`, `ca_path`, `timeout`
  and `retries`.
- `genieacs_task`: `factoryReset`, `connection_request`, `file_type`, `target_file_name`,
  `skip_if_queued` (no duplicate task when a rollout play runs again), and an `executed` return value
  that says whether the device ran the task or queued it.
- `genieacs_preset`: `channel`, `schedule`, raw `configurations`, and `precondition` as a dict.
- Inventory: `compose`, `groups`, `keyed_groups`, inventory caching, `parameters`, `page_size`,
  `connection_local`, and the host variables `genieacs_oui`, `genieacs_product_class`,
  `genieacs_registered`, `genieacs_connection_request_url`, `genieacs_ip` and `genieacs_parameters`.

### Changed

- ansible-core 2.16 or later is required.
- The NBI client pages through large device lists, retries reads and idempotent writes on 429, 502, 503
  and 504 or a lost connection, and never retries task creation.
- Errors name the cause and carry the HTTP status: wrong credentials, an unreachable ACS, a TLS failure,
  an unknown device, or a URL that points at the UI instead of the NBI. Passwords never appear in them.
- Device IDs, names and tags are escaped in every URL, including `/`, `?`, `#`, spaces, `.` and `~`.
  GenieACS answers 404 to a literal `.` or `~` in a tag, preset, provision or virtual parameter name.
- Credentials written inside `acs_url` are used for authentication and removed from the URL, so no error
  message can show them.
- When two device IDs give the same inventory hostname (for example IDs that differ only by case), the
  second host gets a short stable suffix. In 0.1 the second device was dropped from the inventory.
- `genieacs_fault` refuses an empty `device_id`, `fault_id`, `channel` or `query`, which would clear every
  fault in the fleet. Set `query: {}` to clear every fault on purpose.

### Tests and CI

- Unit tests, and integration tests that build the collection tarball and drive it with
  `ansible-playbook` and `ansible-inventory` against an in-repo mock of the GenieACS NBI.
- CI runs the full `ansible-test sanity` suite and pytest on ansible-core 2.16 and 2.21.

## 0.1.1 (2026-10-13)

Docs-only release. The plugins and modules are unchanged from 0.1.0.

- README rewritten: short overview and quick start, with the details moved into `docs/` (getting started, configuration, usage).
- New banner and social preview.
- `galaxy.yml` now sets `documentation:`, so Galaxy links to the getting started guide.
- The package no longer ships repo-only files (agent instructions, issue tracker config and hooks, CodeRabbit config).
- Related projects point at genieacs-container and genieacs-sim-container (the renamed genieacs-sim-docker).

## 0.1.0 (2026-04-03)

First release.

- `geiserx.genieacs.genieacs` dynamic inventory plugin.
- `genieacs_task`, `genieacs_preset` and `genieacs_provision` modules.
