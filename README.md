<p align="center">
  <img src="https://raw.githubusercontent.com/GeiserX/genieacs-ansible/main/docs/images/banner.svg" alt="genieacs-ansible" width="900"/>
</p>

<h1 align="center">genieacs-ansible</h1>

<p align="center">
  <a href="https://github.com/GeiserX/genieacs-ansible/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/GeiserX/genieacs-ansible/ci.yml?branch=main&style=flat-square&logo=github&label=CI" alt="CI"/></a>
  <a href="https://github.com/GeiserX/genieacs-ansible/blob/main/LICENSE"><img src="https://img.shields.io/github/license/GeiserX/genieacs-ansible?style=flat-square" alt="License"/></a>
  <a href="https://galaxy.ansible.com/ui/repo/published/geiserx/genieacs/"><img src="https://img.shields.io/badge/galaxy-geiserx.genieacs-blue?style=flat-square&logo=ansible" alt="Ansible Galaxy"/></a>
  <a href="https://github.com/GeiserX/genieacs-ansible/stargazers"><img src="https://img.shields.io/github/stars/GeiserX/genieacs-ansible?style=flat-square&logo=github" alt="GitHub Stars"/></a>
  <a href="https://owndata.club/projects/genieacs/"><img src="https://owndata.club/assets/badge/member.svg" alt="Member of OwnDataClub"/></a>
</p>

<p align="center"><strong>Ansible Galaxy collection for GenieACS TR-069 ACS: keep presets, provisions and device operations as reviewed, version-controlled code.</strong></p>

## Features

- **Dynamic inventory** (`geiserx.genieacs.genieacs`): every CPE becomes a host, grouped by manufacturer, model, firmware and tags. It supports `compose`, `groups`, `keyed_groups` and inventory caching.
- **Configuration as code**, with `--check` and `--diff` on every module:
  - `genieacs_preset`: presets (precondition, events, provisions, weight, channel, schedule).
  - `genieacs_provision`: provision scripts.
  - `genieacs_virtual_parameter`: virtual parameter scripts.
  - `genieacs_file`: firmware and configuration files.
- **Device operations**:
  - `genieacs_task`: reboot, factory reset, firmware download, get and set parameters, add, delete and refresh objects. It reports whether the device ran the task or queued it.
  - `genieacs_tag`: add or remove device tags, for rollout groups.
  - `genieacs_fault`: list and clear faults.
  - `genieacs_device_info`: read devices and any parameter.
- **Safe by default**: TLS verification with a custom CA, timeouts, retries only for idempotent calls, passwords never logged, clear errors for bad credentials and an unreachable ACS.
- **No third-party Python dependencies**: HTTP goes through Ansible's own `open_url`.

## Quick start

```bash
ansible-galaxy collection install geiserx.genieacs
printf 'plugin: geiserx.genieacs.genieacs\nacs_url: http://genieacs:7557\n' > genieacs.yml
ansible-inventory -i genieacs.yml --graph
```

Requires ansible-core 2.16 or later. The inventory file name must end in `genieacs.yml` or `genieacs.yaml`. To set the ACS URL once for every module, use `module_defaults` with the `group/geiserx.genieacs.genieacs` action group, as shown in [Usage](https://github.com/GeiserX/genieacs-ansible/blob/main/docs/usage.md).

## Documentation

- [Getting started](https://github.com/GeiserX/genieacs-ansible/blob/main/docs/getting-started.md): install, first inventory, first playbook
- [Configuration](https://github.com/GeiserX/genieacs-ansible/blob/main/docs/configuration.md): connection options, TLS, authentication, inventory options
- [Usage](https://github.com/GeiserX/genieacs-ansible/blob/main/docs/usage.md): every module, change review with `--check --diff`, rollback, fleet rollouts
- [Upgrading](https://github.com/GeiserX/genieacs-ansible/blob/main/UPGRADING.md): what changed in 1.0.0 and how to adapt
- [Changelog](https://github.com/GeiserX/genieacs-ansible/blob/main/CHANGELOG.md)

## Related projects

Part of the GenieACS family: [genieacs-container](https://github.com/GeiserX/genieacs-container), [genieacs-mcp](https://github.com/GeiserX/genieacs-mcp), [genieacs-ha](https://github.com/GeiserX/genieacs-ha), [genieacs-services](https://github.com/GeiserX/genieacs-services), [genieacs-sim-container](https://github.com/GeiserX/genieacs-sim-container). The full list is in [genieacs-container's related projects](https://github.com/GeiserX/genieacs-container/blob/main/docs/related.md).

## Useful tools & discounts

If you are deploying GenieACS, these tools and discounts pair well with this collection:

- **[Seeed Studio](https://www.seeedstudio.com/?ref=z9chjIn)** — mini PCs and single-board computers to run GenieACS in a homelab.
- **[Hostinger VPS](https://www.hostinger.com/vps-hosting?REFERRALCODE=ZETQINFOOMAB)** — a Linux VPS to deploy GenieACS onto with this collection; **up to 20% off** your first 12+ month plan (code `ZETQINFOOMAB`).
- **[Better Stack](https://betterstack.com/?ref=b-kcns)** — uptime monitoring and alerts for the GenieACS UI, CWMP and NBI endpoints.
- **[CashPilot](https://github.com/GeiserX/CashPilot)** — another project by the same author: a self-hosted dashboard that puts idle homelab hardware to work.
- More tools and discounts across GeiserX projects: **[geiserx.github.io/referrals](https://geiserx.github.io/referrals/)**.

<sub>Some links above may be affiliate links — if you use them, the author may earn a small commission at no extra cost to you, which helps keep this project maintained. Direct support: [GitHub Sponsors](https://github.com/sponsors/geiserx) · [Buy Me a Coffee](https://www.buymeacoffee.com/geiser).</sub>

## License

Open-source use is licensed under [GPL-3.0-or-later](https://github.com/GeiserX/genieacs-ansible/blob/main/LICENSE).

**Commercial Licensing:** Want to embed or bundle this collection inside a closed-source or
proprietary product without GPL-3.0 copyleft obligations? Commercial licenses are available —
contact [acsdesk@protonmail.com](mailto:acsdesk@protonmail.com).
