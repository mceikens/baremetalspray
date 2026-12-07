# Architecture

## Goal

A server is described by files in a repository, not by playbooks. The collection provides the playbooks and roles once, every consuming repository only holds data. Cloning the collection is never necessary: it is installed with `ansible-galaxy`.

## Building blocks

```
playbooks/        four entry points
roles/<library>   one role per library key in libraries.yml
roles/package     shared install and version logic for apt and dnf
roles/config      configuration rollout (data/, commands, compose)
roles/provision   shared provisioning tasks
plugins/modules   db_provision, kv_provision
```

| Playbook | Reads | Changes |
|---|---|---|
| `install_server_libs` | `server.yml`, `libraries.yml`, `crontabs/`, `provisioning/` | packages, services, firewall, crontabs, users |
| `update_server_libs` | `server.yml`, `libraries.yml` | packages |
| `rollout_server_config` | `data/`, `libraries.yml` | files, runs commands |
| `provision_services` | `provisioning/` | service content |

## Data flow

```
repository                         controller                  server
servers/web01/server.yml    ──┐
servers/web01/libraries.yml ──┼──►  playbook  ──► role per library ──► packages, services
servers/web01/data/         ──┘         │
servers/web01/provisioning/             └──► modules ──► local CLI / socket
```

1. A playbook loads `server.yml` and `libraries.yml` of the current inventory host into variables (`server_config`, `server_libraries`).
2. For each key in `libraries.yml` the role `mceikens.baremetalspray.<key>` is included dynamically (hyphens become underscores). Adding a library means adding a role, nothing else.
3. The role receives its section as `library_config`.

## Why one role per library

A library differs in package names, repositories, service names and post-install steps, but all follow the same lifecycle (check, install, update, configure). A fixed set of task files per role (`main`, `check`, `update`, optionally `provision`) makes every library behave the same way for the playbooks, and the shared `package` role keeps the version logic in one place.

## Dual package manager support

`server.yml` names the package manager. Roles select `repo_apt.yml` or `repo_dnf.yml` and package names per family. The `package` role has an `apt.yml` and a `dnf.yml`. The `server.yml` is verified against the real server so that a copy-paste mistake cannot install the wrong thing.

## No dependency on other collections

Everything is done with `ansible.builtin` modules and the shell tools of the system (`ufw`, `firewall-cmd`, `semanage`, `crontab`, ...). The modules in `plugins/modules` talk to the database CLIs and the Redis protocol directly. The result: one `ansible-galaxy` install is enough, and the collection does not break when a third party collection changes.

## State on the server

The collection stores small stamp files in `/var/lib/baremetalspray`. Nothing else is stored; the repository is the only source of truth. See [Rollout and state](rollout-and-state.md).
