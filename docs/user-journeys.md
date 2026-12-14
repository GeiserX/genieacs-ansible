# User journeys: 1.0.0

We walked the collection the way an ISP operations engineer would: from the built tarball, following
only the docs, against a real ACS. Nothing ran from the checkout.

## Setup

- GenieACS 1.2.16.9 (`drumsergio/genieacs:1.2.16.9`) on MongoDB, with three CPEs from genieacs-sim
  (`202BC1-BM632w-000100` to `000102`, TR-098).
- A Caddy proxy in front of the NBI with basic auth and a certificate from an internal CA, for the TLS and
  credential journeys.
- ansible-core 2.21.7 in a scratch virtualenv. The tarball was built with `ansible-galaxy collection build`
  and installed into an empty collections path.
- For comparison, 0.1.1 from Galaxy against the same ACS.

## Journeys

| # | Journey | 0.1.1 | 1.0.0 |
|---|---|---|---|
| 1 | First inventory: `ansible-inventory --graph` and `--host` | Hosts and `tag_*` groups only. Manufacturer, model, serial, firmware and last inform were empty strings. | All three CPEs, with `manufacturer_*`, `model_*`, `firmware_*` and `tag_*` groups, and every host variable filled. |
| 2 | Act on inventory hosts: `hosts: tag_managed` with `genieacs_task` reboot, `--check` | Ansible tried to SSH into the CPE. | Runs on the controller. Only the tagged device shows `changed`. |
| 3 | Configuration as code: provisions, virtual parameters and a preset from a git repo, `--check --diff` | No diff. | A unified diff of the script per provision. A rerun with no edit reports `changed=0`. |
| 4 | Rollback: `git revert` the last change and apply | No preview of the change. | The diff shows the revert. After the run, the stored script equals the reverted file. |
| 5 | Firmware rollout: upload a file, tag a canary, push a download task, read the device back | No file, tag or device read modules. | The upload is idempotent (`changed=false` the second time). With `skip_if_queued`, a rerun queues no second task. |
| 6 | Faults: list in check mode, clear by code | No module. | Listed without clearing in check mode. Cleared by code. |
| 7 | Bad script | `HTTP Error 400: Bad Request`, without the reason. | `HTTP 400: SyntaxError: Unexpected identifier 'is'`, `status=400`. |
| 8 | Wrong password through the proxy | Not reachable: 0.1.1 has no way to trust the private CA (journey 9). | `HTTP 401, the NBI refused the credentials. Check acs_username and acs_password.` |
| 9 | Private CA without `ca_path` | `urlopen error [SSL: CERTIFICATE_VERIFY_FAILED]`, and no option to give the CA. | `failed TLS verification (...). Set ca_path to the CA bundle that signed the NBI certificate`. With `ca_path`, it works and verification stays on. |
| 10 | Unreachable ACS | `urlopen error [Errno 61] Connection refused`, without a hint. | `cannot reach GenieACS NBI (Connection refused). Check acs_url and that the NBI port (7557 by default) is reachable from the controller.` |

## Problems found and fixed during the walk

Each was fixed, given a regression test where the test suite can see it, and walked again.

- **F1.** On ansible-core 2.21, a TLS failure came back wrapped in a connection error, so the message
  blamed the network. The client now unwraps it and names `ca_path`.
- **F2.** When the inventory fails, ansible-core logs a warning and goes on with zero hosts, exit code 0.
  A play then does nothing and looks green. This is Ansible's default, not the plugin's. The docs now tell
  you to set `any_unparsed_is_failed = true` in `ansible.cfg`. With it, the run exits 1 when the
  GenieACS source fails. `unparsed_is_failed` is not enough: it fails only when every source fails, so
  with a static inventory next to the GenieACS file the run still exited 0.
- **F3.** Every CPE printed its own Python interpreter discovery warning. The `genieacs` group now sets
  `ansible_python_interpreter=auto_silent`. ansible-core 2.19 and later does not template strings set by
  an inventory plugin, so a `{{ ... }}` value could not be used.
- **F4.** A rerun of the rollout play queued a duplicate download task each time. `genieacs_task` now has
  `skip_if_queued`. It is off by default, because a second reboot can be intended.

## Not a problem

- `InternetGatewayDevice.DeviceInfo.UpTime` came back `null` for one device. The simulator never reported
  that parameter, and the module returns `null` for a parameter that GenieACS does not hold.

## Clean-up

The ACS, MongoDB, simulator and proxy containers, the scratch virtualenvs and the walk directories were
removed after the walk.
