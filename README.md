# BareMetalSpray

Collection `mceikens.baremetalspray`, repository https://github.com/mceikens/baremetalspray.git

Ansible collection to install, update, configure and provision servers.

| Playbook | Purpose |
|---|---|
| `install_server_libs` | install the packages from `libraries.yml` |
| `update_server_libs` | bring installed packages to the versions in `libraries.yml` |
| `rollout_server_config` | transfer `data/` and run `rollout_config_behavior` |
| `provision_services` | databases, users and permissions from `provisioning/` |

(Playbook names in collections must not contain hyphens.)

## Include it in your repository

`requirements.yml`:

```yaml
collections:
  - name: git+https://github.com/mceikens/baremetalspray.git
    type: git
    version: v1.0.0
```

```bash
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs
```

Or from your own playbook:

```yaml
- ansible.builtin.import_playbook: mceikens.baremetalspray.install_server_libs
```

## Layout of your repository

```
inventory.yml
requirements.yml
servers/
  <hostname as in the inventory>/
    server.yml
    libraries.yml
    data/
    provisioning/
```

If `servers/` is not next to the inventory: `-e servers_dir=/path/to/servers`.
Select hosts with `--limit web01` or `-e target_hosts=orgaKey`.

## server.yml

```yaml
os:
  distribution: Rocky
  version: "10"
package_manager: dnf
deploy_method: ansible
```

Values: `distribution` is `Rocky`, `Debian` or `Ubuntu`; `package_manager` is `dnf`, `apt` or `yum`
(`yum` uses the dnf tasks); `deploy_method` is `ansible` (default) or `tar`.

CentOS 7 / plain yum is no longer supported by current Ansible.

## libraries.yml

```yaml
nginx:
  version: "1.30"
  vendor_repo: true
  rollout_config_behavior:
    - nginx -t
    - service nginx reload
mariadb:
  version: "11.8"
```

| Key | Default | Effect |
|---|---|---|
| `version` | required | target version, as a string |
| `vendor_repo` | `false` | use the vendor repository instead of the distribution repository |
| `allow_major_upgrade` | `false` | allow a major version change (up or down) |
| `allow_downgrade` | update: `true`, install: `false` | allow downgrades |
| `major_version_parts` | MariaDB 2, nginx 1 | version parts that form the major version |
| `rollout_config_behavior` | none | commands run after the configuration rollout |

- `"1.30"` matches any installed 1.30.x. Specify `"1.30.1"` for an exact patch.
- Distribution repositories usually offer only one version. Use `vendor_repo: true` for others.
- No backup and no `mariadb-upgrade` is performed. Downgrading MariaDB data is not safe without a backup.

## Update libraries

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.update_server_libs --limit web01
ansible-playbook -i inventory.yml mceikens.baremetalspray.update_server_libs -e libs=nginx
```

- Compares the installed version of each library with `libraries.yml` and installs on difference.
- Servers are processed one by one and the run stops at the first error. In parallel: `-e update_serial=5`.
- No explicit restart and no configuration rollout.

## Roll out configuration

Everything under `servers/<host>/data/` is transferred relative to `/`:
`data/etc/nginx/nginx.conf` -> `/etc/nginx/nginx.conf`. Packages must already be installed.

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.rollout_server_config
```

- Files are copied first, then the commands run in order. The first failure aborts the host.
- Commands run if a file under `data` changed, the library entry changed or the last run failed.
  Force with `-e config_force_rollout=true`.
- No rollback: if e.g. `nginx -t` fails, the new files are already on the server.
- Existing files keep owner and mode, new files belong to root. Nothing is deleted on the server.
- No commands run in check mode.

### Deploy method (server.yml)

- `ansible`: transfers each file with the copy module. Decrypts ansible-vault files.
- `tar`: packs `data/` locally, transfers it once and replaces only changed files. Faster with many files.
  New files take the local mode (minus umask). Needs `tar` locally and `tar` and `bash` on the server.
  Does not support vault files and transfers nothing in check mode.

## Provision services

> **Warning:** The file is the source of truth. By default, databases (including their data) and users
> that are not listed are **deleted**. Create a backup and review with `--check` first.

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.provision_services --limit db01 --check
ansible-playbook -i inventory.yml mceikens.baremetalspray.provision_services --limit db01
```

Files in `servers/<host>/provisioning/` (`.yml` or `.yaml`): `mysql` / `mariadb` (MariaDB) and
`postgre` / `postgres` / `postgresql` (PostgreSQL).
Example: `examples/consumer/servers/db01/provisioning/mysql.yml`.

- `databases`, `users` and `permissions` are required (empty: `{}`).
- Password: exactly one of `stringData`, `base64Data`, `environmentData`. `secret_store_ref` is not
  implemented yet. `environmentData` is read on the Ansible controller. Base64 is not encryption;
  protect secrets with ansible-vault.
- All privileges: `"*"` (quoted, otherwise it is invalid YAML).
- Admin password: user `root` (PostgreSQL also accepts `postgres`). The admin is never deleted.
- Always protected: system databases, `root`, `mariadb.sys`, `mysql`, `debian-sys-maint`, `postgres`, `pg_*`.
- MariaDB: optional `host` per user, default `localhost`. Oracle MySQL is not supported.
- PostgreSQL 13+ (not installed by this collection): table privileges only in schema `public`; default
  privileges apply to tables created by `postgres`; `DROP` cannot be granted (tied to ownership).
  PUBLIC loses its privileges on managed databases. `charset`/`collation` only apply on creation.

### behavior (optional, per provisioning file)

| Key | Default | Effect |
|---|---|---|
| `remove_databases` | `true` | delete databases that are not listed |
| `remove_users` | `true` | delete users that are not listed |
| `revoke_permissions` | `true` | revoke surplus privileges; `false`: only add (PostgreSQL: PUBLIC, elevated attributes and memberships also stay) |
| `update_passwords` | `true` | update passwords of existing users including the admin; `false`: set on creation only |
| `protected_databases` | `[]` | never deleted |
| `protected_users` | `[]` | never deleted |

## Structure and extending

- `roles/<library>`: `tasks/main.yml` (install), `tasks/check.yml` (version check), `tasks/update.yml`
  (update process), `defaults/main.yml` (`<name>_package_names`, `<name>_major_parts`).
  Use `roles/nginx` as a template; hyphens in the key become `_`.
- `roles/<service>/tasks/provision.yml`: provisioning process; shared logic in `roles/provision` and
  `plugins/modules/db_provision.py`.
- After changes, raise the version in `galaxy.yml` and create a git tag.

State files on the server are stored in `/var/lib/baremetalspray`.

Author: MCEikens - Eike Drost <dialog@mceikens.de>
