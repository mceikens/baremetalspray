# Playbooks

All playbooks are part of the collection and are called with their fully qualified name. Playbook names contain underscores because collections do not allow hyphens.

| Playbook | Purpose |
|---|---|
| `mceikens.baremetalspray.install_server_libs` | Install the libraries from `libraries.yml`, apply crontabs, firewall rules and provisioning. |
| `mceikens.baremetalspray.update_server_libs` | Bring installed libraries to the versions in `libraries.yml`. |
| `mceikens.baremetalspray.rollout_server_config` | Transfer `data/` and run `rollout_config_behavior` and the Docker Compose rollout. |
| `mceikens.baremetalspray.provision_services` | Reconcile databases, users and permissions from `provisioning/`. |

Common options: `--limit <host>`, `-e target_hosts=<group>`, `-e servers_dir=<path>`, `--check`, `--diff`.

## install_server_libs

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs
```

1. Loads `server.yml` and `libraries.yml` and verifies `server.yml` against the real server.
2. Verifies that every library has a quoted `version` (except libraries that do not need one).
3. Runs the version check of every library. A blocked major upgrade or downgrade fails here, before anything is installed.
4. Runs the role of every library in the order of the file.
5. Applies the provisioning file of every installed library that has one (`mariadb` -> `provisioning/mariadb.yml`).

Installing never downgrades unless `allow_downgrade: true` is set.

## update_server_libs

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.update_server_libs --limit web01
ansible-playbook -i inventory.yml mceikens.baremetalspray.update_server_libs -e libs=nginx
ansible-playbook -i inventory.yml mceikens.baremetalspray.update_server_libs -e libs=nginx,mariadb
```

- Compares the installed version of each library with `libraries.yml` and only touches libraries that differ.
- `-e libs=` limits the run to some libraries.
- Hosts are processed one by one and the run stops at the first error (`-e update_serial=5` for parallel hosts).
- Downgrades are allowed by default during updates (the version in `libraries.yml` wins). Set `allow_downgrade: false` to forbid them.
- No explicit service restart, no configuration rollout, no provisioning.

## rollout_server_config

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.rollout_server_config
```

See [Configuration rollout](05-configuration-rollout.md).

## provision_services

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.provision_services --limit db01 --check
ansible-playbook -i inventory.yml mceikens.baremetalspray.provision_services --limit db01
```

Applies every file in `servers/<host>/provisioning/` without installing anything. See [Provisioning](06-provisioning.md).

## Check mode

`--check` is supported everywhere, with these limits: no rollout commands run, the `tar` deploy method transfers nothing, services are not started and crontabs are not changed. Provisioning reports what it would change.

## Typical workflows

| Goal | Steps |
|---|---|
| New server | Create the folder, `install_server_libs`, `rollout_server_config`. |
| Change a config file | Edit `data/...`, `rollout_server_config`. |
| New version | Change `version`, `update_server_libs -e libs=<name>`. |
| New database user | Edit `provisioning/<service>.yml`, `provision_services --check`, then without `--check`. |
