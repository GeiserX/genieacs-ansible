# CLAUDE.md — genieacs-ansible

## Overview
Ansible Galaxy collection for managing GenieACS TR-069 ACS instances as code. A dynamic inventory plugin turns CPE devices into hosts, and eight modules manage presets, provisions, virtual parameters, files, tags, tasks and faults, and read devices.

## Tech Stack
- Python 3.10+, ansible-core >= 2.16 (`meta/runtime.yml`)
- No external Python dependencies (HTTP through `ansible.module_utils.urls.open_url`)
- pytest for tests, GitHub Actions CI
- Published on Ansible Galaxy as `geiserx.genieacs`

## Development
```bash
# Unit and integration tests (integration builds the tarball and runs ansible-playbook/ansible-inventory
# against tests/mock_nbi.py). Needs ansible-core, pytest and pyyaml in the same Python.
python -m pytest -q tests

# Lint and sanity, as CI runs them
flake8 plugins/ tests/ --max-line-length 120 --ignore E501,W503,E402
ansible-galaxy collection build --force && ansible-galaxy collection install --force geiserx-genieacs-*.tar.gz
cp -r tests ~/.ansible/collections/ansible_collections/geiserx/genieacs/
(cd ~/.ansible/collections/ansible_collections/geiserx/genieacs && ansible-test sanity --python 3.12 --requirements)

# A mock NBI to try things by hand
python tests/mock_nbi.py --port 7557
```

Run sanity on the installed collection, not the checkout: the `.beads/hooks` shell scripts fail the `shebang` test and never ship.

## Architecture
- `plugins/module_utils/genieacs_client.py` — the only place that talks HTTP to the NBI. Error classes, retries, paging, URL escaping, TLS options.
- `plugins/module_utils/genieacs_common.py` — shared connection argument spec, client construction, query parsing, and `device_summary()` (used by the inventory and `genieacs_device_info`).
- `plugins/module_utils/genieacs_script.py` — the whole logic of `genieacs_provision` and `genieacs_virtual_parameter` (same resource shape).
- `plugins/doc_fragments/genieacs.py` — docs of the connection options, shared by every module.
- `plugins/inventory/genieacs.py` — dynamic inventory (Constructable, Cacheable).
- `plugins/modules/genieacs_{preset,provision,virtual_parameter,file,tag,task,fault,device_info}.py` — modules.
- `meta/runtime.yml` — `requires_ansible` and the `genieacs` action group (every module must be listed; a test checks it).
- `tests/mock_nbi.py` — in-memory NBI that answers like GenieACS 1.2.16. `tests/unit/` (client over real HTTP, pure logic, repo guards), `tests/integration/` (built tarball through the real CLIs).
- `galaxy.yml` — Galaxy manifest. `build_ignore` keeps tests, docs and repo tooling out of the tarball.

## Key Rules
- Never hardcode ACS credentials; use inventory file variables or Ansible vault
- Inventory files must end in `genieacs.yml` or `genieacs.yaml` for plugin recognition
- No external Python packages required beyond Ansible itself
- Modules and `module_utils` import only the stdlib, `ansible.module_utils.*` and this collection's `module_utils` (a test enforces it), so they stay dual-licensable
- A new module uses `genieacs_argument_spec()`, the `geiserx.genieacs.genieacs` doc fragment, supports check mode, supports diff when it manages a stored object, and is added to the action group, `README.md` and `docs/usage.md` (tests enforce the last three)
- Part of the broader GenieACS ecosystem (container, MCP, HA, sim)
- Follow [Conventional Commits](https://conventionalcommits.org) format

## Boundaries

### Always (do without asking)
- Read any file in the repository
- Modify plugin code under `plugins/`
- Update documentation and README
- Add new modules following the existing pattern

### Ask First
- Add external Python dependencies (collection should stay stdlib-only)
- Change the Galaxy namespace or collection name
- Modify the CI/CD publish workflow

### Never
- Commit secrets or API credentials
- Force push to git
- Remove `galaxy.yml` or `meta/runtime.yml`
- Add Python dependencies beyond the standard library

## Code Style
- **Python:** Follow PEP 8, type hints where practical, `from __future__ import annotations`
- **Modules:** Include `DOCUMENTATION`, `EXAMPLES`, `RETURN` docstrings in Ansible format. Quote any doc line that contains `: ` — a doc block that is not valid YAML makes `ansible-inventory` return an empty inventory with exit code 0 (a test parses every block)
- **Client:** All API calls go through `plugins/module_utils/genieacs_client.py`
- **Error handling:** The client raises `GenieACSError` subclasses; modules call `fail(module, exc)` from `genieacs_common`, which adds the HTTP `status`
- **Commit messages:** `type: description` format (e.g., `feat: add virtual_parameter module`)

## Learned Patterns
Checked against a real GenieACS 1.2.16.9 with genieacs-sim on 2026-12-14:
- **Device documents have no `summary` field.** Identity is in `_deviceId` (`_Manufacturer`, `_OUI`, `_ProductClass`, `_SerialNumber`), times in `_lastInform` and `_registered`, the rest in `InternetGatewayDevice.*` (TR-098) or `Device.*` (TR-181) as `{_value, _type, _timestamp}`.
- **The NBI pages with `skip`, `limit` and `sort`** (no cursor). Sort by `_id` so `skip` stays stable. Every collection accepts `query` (JSON) and `projection` (comma list).
- **Tasks:** `POST /devices/<id>/tasks?timeout=<ms>&connection_request` answers 200 when the device ran it, 202 when queued, 404 `No such device`.
- **Provisions and virtual parameters are PUT as plain text**; a JavaScript syntax error answers 400 with the `SyntaxError`.
- **Presets use `_id` as the name.** PUT replaces the whole document. `DELETE` of a missing preset answers 200.
- **Files** are PUT with `fileType`, `oui`, `productClass`, `version` headers; GET returns `length` and `metadata` but no checksum.
- **Tags:** `POST`/`DELETE /devices/<id>/tags/<tag>` are idempotent (200 either way).
- **ansible-core 2.19+ does not template strings set by an inventory plugin**, so never set a `{{ ... }}` host or group variable from the plugin.
- **The inventory plugin must sanitize device IDs** — TR-069 IDs contain characters invalid for Ansible hostnames.

## Security
- Use environment variables (`ACS_URL`, `ACS_USER`, `ACS_PASS`) or Ansible Vault for credentials
- `acs_password` is `no_log: true` in the shared argument spec; error messages strip `user:pass@` from URLs
- `validate_certs` defaults to true; `ca_path` takes a private CA

*Generated by [LynxPrompt](https://lynxprompt.geiser.cloud) CLI*

<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:6cd5cc61 -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

**Architecture in one line:** issues live in a local Dolt DB; sync uses `refs/dolt/data` on your git remote; `.beads/issues.jsonl` is a passive export. See https://github.com/gastownhall/beads/blob/main/docs/core-concepts/sync-concepts.md for details and anti-patterns.

## Agent Context Profiles

The managed Beads block is task-tracking guidance, not permission to override repository, user, or orchestrator instructions.

- **Conservative (default)**: Use `bd` for task tracking. Do not run git commits, git pushes, or Dolt remote sync unless explicitly asked. At handoff, report changed files, validation, and suggested next commands.
- **Minimal**: Keep tool instruction files as pointers to `bd prime`; use the same conservative git policy unless active instructions say otherwise.
- **Team-maintainer**: Only when the repository explicitly opts in, agents may close beads, run quality gates, commit, and push as part of session close. A current "do not commit" or "do not push" instruction still wins.

## Session Completion

This protocol applies when ending a Beads implementation workflow. It is subordinate to explicit user, repository, and orchestrator instructions.

1. **File issues for remaining work** - Create beads for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Handle git/sync by active profile**:
   ```bash
   # Conservative/minimal/default: report status and proposed commands; wait for approval.
   git status

   # Team-maintainer opt-in only, unless current instructions forbid it:
   git pull --rebase
   git push
   git status
   ```
5. **Hand off** - Summarize changes, validation, issue status, and any blocked sync/commit/push step

**Critical rules:**
- Explicit user or orchestrator instructions override this Beads block.
- Do not commit or push without clear authority from the active profile or the current user request.
- If a required sync or push is blocked, stop and report the exact command and error.
<!-- END BEADS INTEGRATION -->

## Where the tracker syncs

This repo is public, so its tracker syncs only to the private remote named by `sync.remote` in `.beads/config.yaml`. The block above says sync uses "your git remote". Here that never means this GitHub repo. Don't add it as a Dolt remote and don't push `refs/dolt/*` to it.
