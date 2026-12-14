# Configuration

## Connection options

Every module and the inventory plugin take the same connection options.

| Option | Default | Environment variable | Description |
|--------|---------|----------------------|-------------|
| `acs_url` | (required) | `ACS_URL` | GenieACS NBI URL, for example `http://genieacs:7557` |
| `acs_username` | `""` | `ACS_USER` | Basic-auth username |
| `acs_password` | `""` | `ACS_PASS` | Basic-auth password. Never logged. |
| `validate_certs` | `true` | `ACS_VALIDATE_CERTS` | Verify the NBI's TLS certificate for `https://` URLs |
| `ca_path` | | `ACS_CA_PATH` | PEM CA bundle that signed the NBI's certificate |
| `timeout` | `30` | | HTTP timeout per request, in seconds |
| `retries` | `2` | | Retries when the NBI is unreachable or answers 429, 502, 503 or 504 |

`retries` applies only to reads and to writes that are safe to repeat. Creating a device task is never
retried, so a network error cannot queue the same reboot twice. The waits between tries are 1, 2, 4...
seconds.

Do not put credentials in `acs_url` (for example `http://user:pass@host:7557`). Use `acs_username` and
`acs_password` or their environment variables. The modules remove a `user:pass@` part from every error
message, but Ansible can still show the URL option in other output.

### Set the connection once

All modules belong to the `geiserx.genieacs.genieacs` action group. Set the options once per play:

```yaml
- hosts: localhost
  gather_facts: false
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: https://acs.example.net:7557
      acs_username: ansible
      acs_password: "{{ vault_acs_password }}"
      ca_path: /etc/ssl/certs/acs-ca.pem
  tasks:
    - geiserx.genieacs.genieacs_device_info:
        device_id: 202BC1-BM632w-000001
```

## Inventory file

The inventory file name must end in `genieacs.yml` or `genieacs.yaml`. It takes all the connection
options above, plus:

| Option | Default | Description |
|--------|---------|-------------|
| `plugin` | | Always `geiserx.genieacs.genieacs` |
| `device_query` | `""` | MongoDB-style query to filter devices, as a JSON string or a mapping, for example `{"_tags": "managed"}` |
| `limit` | `0` | Maximum number of devices; `0` means no limit |
| `page_size` | `1000` | Devices fetched per NBI request |
| `groups_from` | `[manufacturer, model, firmware, tags]` | Which built-in groups to build |
| `parameters` | `[]` | Extra parameter paths to read, exposed in `genieacs_parameters` |
| `connection_local` | `true` | Set `ansible_connection=local` and `ansible_python_interpreter=auto_silent` on the `genieacs` group |
| `compose`, `groups`, `keyed_groups`, `strict` | | As in the `constructed` inventory plugin |
| `cache`, `cache_plugin`, `cache_timeout`, `cache_connection` | | Inventory cache, as in other cached inventory plugins |

A `device_query` that is not a JSON object fails before any request, with a message that says so.

### Fail fast when the inventory fails

When an inventory source fails, Ansible only prints a warning and goes on with an empty inventory. A play
that targets devices then matches no hosts and exits with code 0, so a pipeline reports success for a
rollout that did nothing. Put this in the `ansible.cfg` next to your playbooks:

```ini
[inventory]
enable_plugins = geiserx.genieacs.genieacs, host_list, yaml, ini
any_unparsed_is_failed = true
```

With it, a wrong password, a TLS problem or an unreachable ACS stops the run with exit code 1 and the
plugin's message, for example `HTTP 401, the NBI refused the credentials`. `enable_plugins` also stops the
other inventory plugins from printing their own warnings about the file.

The plugin reads only the fields it needs (a projection), in pages sorted by device ID. A fleet of
100,000 devices is 100 requests of 1,000 small documents.

## Authentication

GenieACS's NBI has no authentication of its own. Put it behind a reverse proxy that adds TLS and basic
auth, and give Ansible a dedicated account there. The proxy answers 401 or 403 to a wrong login. The
modules then fail with "the NBI refused the credentials. Check acs_username and acs_password."

## Protecting the NBI

The NBI API (port 7557) controls the whole fleet: reboots, firmware pushes, parameter changes. Without a
proxy it accepts every request. **Do not expose it to untrusted networks.**

- Run the NBI on a management VLAN, or behind a reverse proxy with TLS and authentication.
- Allow only the hosts that need it through the firewall: the Ansible controller, monitoring.
- Keep `validate_certs: true` in production. Set `ca_path` when the proxy uses a private CA.
