# Getting started

## Install

```bash
ansible-galaxy collection install geiserx.genieacs
```

Or from source:

```bash
git clone https://github.com/GeiserX/genieacs-ansible.git
cd genieacs-ansible
ansible-galaxy collection build
ansible-galaxy collection install geiserx-genieacs-*.tar.gz
```

Requirements:

- ansible-core 2.16 or later (`meta/runtime.yml`). CI tests 2.16 and 2.21.
- GenieACS 1.2 with its NBI API reachable from the Ansible controller (port 7557 by default).
- No third-party Python packages. HTTP goes through Ansible's own `open_url`.

## First inventory

Create an inventory file whose name ends in `genieacs.yml` or `genieacs.yaml`. The plugin only reads
files with that suffix.

```yaml
# fleet.genieacs.yml
plugin: geiserx.genieacs.genieacs
acs_url: http://genieacs:7557
```

If the NBI needs a login, set `ACS_USER` and `ACS_PASS` in the environment, or use Ansible Vault.
Do not write the password in the file in clear text.

Test it:

```bash
ansible-inventory -i fleet.genieacs.yml --graph
```

Output for three simulated Huawei CPEs, one tagged `managed`:

```
@all:
  |--@ungrouped:
  |--@genieacs:
  |  |--202bc1_bm632w_000100
  |  |--202bc1_bm632w_000101
  |  |--202bc1_bm632w_000102
  |--@manufacturer_huawei_technologies_co___ltd:
  |  |--202bc1_bm632w_000100
  |  |--202bc1_bm632w_000101
  |  |--202bc1_bm632w_000102
  |--@model_bm632w:
  |  |--202bc1_bm632w_000100
  |  |--202bc1_bm632w_000101
  |  |--202bc1_bm632w_000102
  |--@firmware_v100r001irqc56b017:
  |  |--202bc1_bm632w_000100
  |  |--202bc1_bm632w_000101
  |  |--202bc1_bm632w_000102
  |--@tag_managed:
  |  |--202bc1_bm632w_000100
```

If the graph is empty, read the warning above it: the plugin says why it could not read the devices. In
pipelines, make that a hard failure with `any_unparsed_is_failed`, as shown in
[Configuration](configuration.md#fail-fast-when-the-inventory-fails).

Each device is a host. Its hostname is the GenieACS device ID in lower case, with every character
other than letters, digits and `_` replaced by `_`. The original ID is in the `genieacs_id` host variable.

## First playbook

CPEs are managed through the ACS, not over SSH. The inventory sets `ansible_connection=local` on every
device, so a play that targets devices runs each module on the controller, and the module calls the NBI.

```yaml
# reboot-managed.yml
- hosts: tag_managed
  gather_facts: false
  module_defaults:
    group/geiserx.genieacs.genieacs:
      acs_url: http://genieacs:7557
  tasks:
    - name: Reboot each managed device
      geiserx.genieacs.genieacs_task:
        device_id: "{{ genieacs_id }}"
        task_name: reboot
```

Try it first in check mode. It confirms that each device exists in GenieACS and changes nothing:

```bash
ansible-playbook -i fleet.genieacs.yml reboot-managed.yml --check
ansible-playbook -i fleet.genieacs.yml reboot-managed.yml
```

Next steps:

- [Configuration](configuration.md): every connection and inventory option, TLS and authentication.
- [Usage](usage.md): every module, and how to review and roll back changes.
