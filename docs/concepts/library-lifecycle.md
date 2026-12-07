# Library lifecycle

## Phases

```
check ──► install / update ──► (provision)
```

| Phase | Task file | Meaning |
|---|---|---|
| check | `tasks/check.yml` | Compare installed and wanted version, enforce approvals. No changes. |
| install | `tasks/main.yml` | Repository, packages, service, library specific setup. |
| update | `tasks/update.yml` | Same as install but only for libraries the check found outdated. |
| provision | `tasks/provision.yml` | Optional. Applies the matching file from `provisioning/`. |

Libraries without a version (`users`, `cron`, `firewall`, `iptables`, `apparmor`, `selinux`) implement check and update as no-ops.

## Version matching

The wanted `version` is a prefix that must end at a version boundary: `"1.30"` matches `1.30`, `1.30.4` and `1.30.4-1~noble`, but not `1.300`. An optional epoch (`5:`) is ignored. On apt systems the package role asks `apt-cache madison` for candidates and picks the first match, on dnf systems it requests `name-<version>.*`.

A library whose installed version already matches is left alone, so repeated installs change nothing.

## Approvals

The check decides if a difference is allowed:

- **Major change.** The first `major_version_parts` parts form the major version. A change needs `allow_major_upgrade: true`. The default is the safe value `false`.
- **Downgrade.** Needs `allow_downgrade: true`. The install playbook defaults to `false`, the update playbook to `true` because the update's purpose is to make the server match the file.

Because the check runs for every library before the first role runs, a blocked change stops the whole run before anything is modified.

## Update flow

`update_server_libs` runs the check for the selected libraries, collects the outdated ones and runs `update.yml` only for those. Hosts are processed serially and the run is aborted on the first error to keep a bad version from spreading.

## Multi-component libraries

Docker (several packages) and PHP (several installations) run the package check for each component: every component is compared against its own wanted version. The library is outdated if any component differs.
