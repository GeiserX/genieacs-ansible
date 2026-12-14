# Usage

The collection ships one inventory plugin and eight modules. Every module supports check mode, and every
module that manages a stored object also supports `--diff`.

| Type | Name | What it does | `--diff` |
|------|------|--------------|----------|
| Inventory | `geiserx.genieacs.genieacs` | Every CPE as a host, grouped by manufacturer, model, firmware and tags | |
| Module | `geiserx.genieacs.genieacs_preset` | Create, update and delete presets | yes |
| Module | `geiserx.genieacs.genieacs_provision` | Create, update and delete provision scripts | yes |
| Module | `geiserx.genieacs.genieacs_virtual_parameter` | Create, update and delete virtual parameter scripts | yes |
| Module | `geiserx.genieacs.genieacs_file` | Upload and delete firmware and configuration files | yes |
| Module | `geiserx.genieacs.genieacs_tag` | Add and remove device tags | yes |
| Module | `geiserx.genieacs.genieacs_task` | Reboot, factory reset, download, get and set parameters, object tasks | |
| Module | `geiserx.genieacs.genieacs_fault` | List and clear faults | |
| Module | `geiserx.genieacs.genieacs_device_info` | Read devices and any parameter (read-only) | |

`ansible-doc geiserx.genieacs.<name>` shows every option and return value.

## Configuration as code

Keep the scripts in git next to the playbook, and let the playbook own the presets:

```
acs/
├── site.yml
├── provisions/
│   └── set_inform_interval.js
└── virtual_parameters/
    └── wan_ip.js
```

```yaml
# site.yml
- hosts: localhost
  gather_facts: false
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: "{{ lookup('env', 'ACS_URL') }}"
  tasks:
    - name: Provisions
      geiserx.genieacs.genieacs_provision:
        name: "{{ item | basename | splitext | first }}"
        script_file: "{{ item }}"
      loop: "{{ query('fileglob', 'provisions/*.js') }}"

    - name: Virtual parameters
      geiserx.genieacs.genieacs_virtual_parameter:
        name: "{{ item | basename | splitext | first }}"
        script_file: "{{ item }}"
      loop: "{{ query('fileglob', 'virtual_parameters/*.js') }}"

    - name: Inform interval for managed devices
      geiserx.genieacs.genieacs_preset:
        name: inform_interval
        precondition: {"_tags": "managed"}
        events:
          "2 PERIODIC": true
        provisions:
          - ["set_inform_interval", "3600"]
```

A second run reports no changes. The modules compare what GenieACS stores with what you asked for, and
write only when they differ. A JSON `precondition` is compared by value, so key order and spacing never
cause a change.

Preset options you leave out (`channel`, `schedule`) are not managed: an update keeps their current value
in GenieACS. Use `configurations` instead of `provisions` for other configuration types, such as
`{"type": "add_tag", "tag": "managed"}`.

GenieACS checks a script's JavaScript syntax on upload. A syntax error fails the task with GenieACS's own
message, for example `HTTP 400: SyntaxError: Unexpected identifier 'is'`, and the stored script stays
as it was.

### Review a change before it goes live

Run the playbook with `--check --diff`. Nothing is written. The output shows each script line by line and
each preset as before and after:

```
TASK [Provisions] **************************************************************
--- before: provisions/set_inform_interval (GenieACS)
+++ after: provisions/set_inform_interval (desired)
@@ -1 +1 @@
-declare("InternetGatewayDevice.ManagementServer.PeriodicInformInterval", {value: 1}, {value: [args[0] || "3600", "xsd:unsignedInt"]});
+declare("InternetGatewayDevice.ManagementServer.PeriodicInformInterval", {value: 1}, {value: [args[0] || "1800", "xsd:unsignedInt"]});

changed: [localhost] => (item=/home/noc/acs/provisions/set_inform_interval.js)
```

Put this output in the merge request, so the reviewer sees exactly what the ACS will receive.

### Roll back

The repository is the source of truth, so a rollback is a revert:

```bash
git revert <commit>
ansible-playbook site.yml --check --diff   # review the rollback
ansible-playbook site.yml
```

To remove an object, set `state: absent` on it rather than deleting the task, so the next run deletes it
from GenieACS.

## Dynamic inventory

Each host gets these variables:

| Variable | Content |
|----------|---------|
| `genieacs_id` | GenieACS device ID (use it as `device_id`) |
| `genieacs_manufacturer`, `genieacs_oui`, `genieacs_product_class`, `genieacs_serial` | Device identity |
| `genieacs_model` | Product class, or `DeviceInfo.ModelName` when it is empty |
| `genieacs_firmware`, `genieacs_hardware` | `DeviceInfo.SoftwareVersion` and `HardwareVersion` (TR-098 and TR-181) |
| `genieacs_last_inform`, `genieacs_registered` | ISO 8601 timestamps |
| `genieacs_connection_request_url`, `genieacs_ip` | Connection request URL and its host; `ansible_host` is set to the host |
| `genieacs_tags` | Device tags |
| `genieacs_parameters` | Values of the `parameters` option, keyed by path |

Filter, read an extra parameter, and build your own groups:

```yaml
plugin: geiserx.genieacs.genieacs
acs_url: http://genieacs:7557
device_query: {"_tags": "managed"}
parameters:
  - InternetGatewayDevice.DeviceInfo.UpTime
keyed_groups:
  - key: genieacs_oui
    prefix: oui
groups:
  huawei: genieacs_manufacturer.startswith('Huawei')
compose:
  uptime: genieacs_parameters['InternetGatewayDevice.DeviceInfo.UpTime']
```

Every option is on [Configuration](configuration.md#inventory-file).

## Fleet rollouts

Tags select the devices for each stage. A rollout moves devices through tags, and presets or plays act on
the tags.

```yaml
# Stage 1: put 10 devices on the canary tag
- hosts: model_bm632w[0:9]
  gather_facts: false
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: http://genieacs:7557
  tasks:
    - geiserx.genieacs.genieacs_tag:
        device_id: "{{ genieacs_id }}"
        tags: [canary]
```

```yaml
# Stage 2: upload the image once, then push it to the canary devices
- hosts: localhost
  gather_facts: false
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: http://genieacs:7557
  tasks:
    - geiserx.genieacs.genieacs_file:
        name: BM632w-2.0.1.bin
        src: firmware/BM632w-2.0.1.bin
        oui: 202BC1
        product_class: BM632w
        version: 2.0.1

- hosts: tag_canary
  gather_facts: false
  serial: 5
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: http://genieacs:7557
  tasks:
    - geiserx.genieacs.genieacs_task:
        device_id: "{{ genieacs_id }}"
        task_name: download
        file_id: BM632w-2.0.1.bin
        file_type: 1 Firmware Upgrade Image
        timeout_ms: 10000
        skip_if_queued: true
      register: push

    - ansible.builtin.debug:
        msg: "{{ 'ran now' if push.executed else 'queued for the next inform' }}"
```

`skip_if_queued: true` makes the play safe to run again. An offline device keeps one queued download,
not one per run.

`genieacs_file` treats a stored file as up to date when its size and metadata match, because GenieACS does
not expose a checksum. Give every build its own file name, or set `force: true` to upload again.

## Device tasks

```yaml
- hosts: tag_managed
  gather_facts: false
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: http://genieacs:7557
  tasks:
    - name: Set the WiFi SSID
      geiserx.genieacs.genieacs_task:
        device_id: "{{ genieacs_id }}"
        task_name: setParameterValues
        parameter_values:
          - ["InternetGatewayDevice.LANDevice.1.WLANConfiguration.1.SSID", "CompanyWiFi", "xsd:string"]

    - name: Refresh the WAN tree at the next inform, without waking the device
      geiserx.genieacs.genieacs_task:
        device_id: "{{ genieacs_id }}"
        task_name: refreshObject
        object_name: InternetGatewayDevice.WANDevice.1.
        connection_request: false
```

GenieACS asks the device to connect and waits up to `timeout_ms` (3000 by default). The return value
`executed` is `true` when the device ran the task in that time. It is `false` when the task is queued for
the device's next inform. In check mode the module only checks that the device exists.

## Faults

```yaml
- name: List the faults of one device, without clearing them
  geiserx.genieacs.genieacs_fault:
    device_id: 202BC1-BM632w-000101
  check_mode: true
  register: faults

- name: Clear every fault with code cwmp.9002, so GenieACS retries
  geiserx.genieacs.genieacs_fault:
    query: {"code": "cwmp.9002"}
```

The module refuses to run without a filter, so a typo cannot clear every fault in the fleet. Pass
`query: {}` on purpose to clear them all.

## Read devices

```yaml
- geiserx.genieacs.genieacs_device_info:
    query: {"_tags": "managed"}
    parameters:
      - InternetGatewayDevice.DeviceInfo.UpTime
  register: managed

- ansible.builtin.debug:
    msg: "{{ managed.devices | map(attribute='firmware') | list }}"
```
