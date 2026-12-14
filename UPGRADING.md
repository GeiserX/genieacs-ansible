# Upgrading

Newest version first.

## 1.0.0

### What changed

- **ansible-core 2.16 or later is required.** Version 0.1 declared 2.14.
- **Inventory host variables now come from the device data that GenieACS stores.** Version 0.1 read a
  `summary` object that GenieACS never returns. Against a real GenieACS, `genieacs_manufacturer`,
  `genieacs_model`, `genieacs_serial`, `genieacs_firmware`, `genieacs_hardware`, `genieacs_last_inform` and
  `ansible_host` were empty, and only the `genieacs` and `tag_*` groups were built. They are now filled,
  and the `manufacturer_*`, `model_*` and `firmware_*` groups appear. Plays that targeted only
  `genieacs` or `tag_*` keep the same hosts, with one exception: a device that 0.1 dropped because its
  hostname collided with another device is now in the inventory (see below).
- **The inventory sets `ansible_connection=local` and `ansible_python_interpreter=auto_silent` on the `genieacs` group.** A play that targets devices
  now runs the modules on the controller. Before, Ansible tried to SSH into each CPE and failed.
- **`ansible_host` is the host of the device's connection request URL.**
- **Hostname collisions no longer drop a device.** When two device IDs sanitize to the same hostname, the
  second one gets a short stable suffix, for example `202bc1_bm632w_000100_1a2b3c4d`.
- **`genieacs_task` checks its options.** `setParameterValues` without `parameter_values`,
  `getParameterValues` without `parameter_names`, `download` without `file_id`, and the object tasks
  without `object_name` now fail before any request. Before, they sent an empty task.
- **`genieacs_task` check mode checks that the device exists.** Before, it always reported success.
- **`genieacs_preset` keeps fields it does not manage.** An update keeps `channel`, `schedule` and any
  other field that the module options leave unset. Before, an update removed them.
- **`genieacs_preset` documents `weight` correctly.** GenieACS applies the higher weight when presets
  conflict. The 0.1 docs said the lower weight won.
- **Errors carry the HTTP status.** Failed tasks return `status` (for example `404`), and the message names
  the likely cause.

### What to do

1. Upgrade ansible-core to 2.16 or later.
2. Look at the groups and hosts again: `ansible-inventory -i <your>.genieacs.yml --graph`. Compare the
   host list of each group a rollout targets with the list from 0.1, so a device that 0.1 dropped does
   not join a rollout by surprise. New `manufacturer_*`, `model_*` and `firmware_*` groups appear.
   Check that no play targets one of them by accident.
3. If you really connect to your CPEs over SSH, add `connection_local: false` to the inventory file.
4. If a play sets `connection: local` or `delegate_to: localhost` only to work around the SSH problem,
   you can remove it. Keeping it is harmless.
5. If you call `genieacs_task` with empty values on purpose, give the values or remove the task.
6. Run your configuration playbook once with `--check --diff`. A preset that has a `channel` or
   `schedule` in GenieACS no longer shows a change for those fields.
