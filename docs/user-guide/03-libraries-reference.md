# Library reference

Every top-level key in `servers/<host>/libraries.yml` is a library. Each library is implemented by a role with the same name (hyphens become underscores). This page lists the keys that are common to all libraries and then every library in detail.

## Common keys

```yaml
nginx:
  version: "1.30"
  vendor_repo: true
  allow_major_upgrade: false
  allow_downgrade: false
  major_version_parts: 1
  rollout_config_behavior:
    - nginx -t
    - service nginx reload
```

| Key | Default | Effect |
|---|---|---|
| `version` | required | Target version as a **quoted string**. `"1.30"` matches any installed 1.30.x, `"1.30.1"` pins the patch level. |
| `vendor_repo` | `false` (Docker, DragonflyDB, PHP: `true`) | Use the vendor repository instead of the distribution repository. |
| `allow_major_upgrade` | `false` | Allow a change of the major version (up or down). |
| `allow_downgrade` | install: `false`, update: `true` | Allow installing an older version than the installed one. |
| `major_version_parts` | per library (see below) | Number of version parts that form the major version. |
| `rollout_config_behavior` | none | Commands that run after the configuration rollout. See [Configuration rollout](05-configuration-rollout.md). |

Libraries that need no version (`users`, `cron`, `firewall`, `iptables`, `apparmor`, `selinux`, `php`) may omit `version`.

Default `major_version_parts`: MariaDB 2, MySQL 2, PostgreSQL 1, Apache 2, nginx 1, Redis, Valkey, DragonflyDB 1, Docker 1.

Distribution repositories usually offer a single version. Use `vendor_repo: true` to reach other versions. No backup and no data migration is performed by this collection, downgrading databases is not safe without a backup.

## nginx

```yaml
nginx:
  version: "1.30"
  vendor_repo: true
  rollout_config_behavior:
    - nginx -t
    - service nginx reload
```

Installs the `nginx` package and enables and starts the service. `vendor_repo: true` uses `nginx.org`. Put `nginx.conf` and `conf.d/*.conf` into `data/etc/nginx/` and roll them out.

## Apache (apache2)

```yaml
apache2:
  version: "2.4"
  vendor_repo: false
  modules: [rewrite, headers, ssl]
  rollout_config_behavior:
    - apache2ctl configtest
    - systemctl reload apache2
```

- Debian and Ubuntu install `apache2` (service `apache2`), Rocky installs `httpd` (service `httpd`).
- `vendor_repo: true` is available on apt systems only: the Sury repository on Debian and the Ondrej PPA on Ubuntu. Rocky always uses the distribution package.
- `modules` enables modules with `a2enmod` on apt systems and restarts Apache when one was enabled. On Rocky, install `mod_*` packages through the configuration instead (the key is rejected there).
- Configuration stays classic: `apache2.conf`, `sites-available/*`, `conf-available/*` (Rocky: `httpd.conf`, `conf.d/*`) go into `data/` and are applied with `rollout_config_behavior`. Enabling sites with `a2ensite` is part of your commands.
- It listens on port 80 like nginx. Do not run both on the same ports.

## MariaDB

```yaml
mariadb:
  version: "11.8"
  vendor_repo: true
```

Installs MariaDB (`mariadb-server`, vendor repository on Rocky: `MariaDB-server`) and starts the service `mariadb`. A matching `provisioning/mariadb.yml` is applied right after the installation, see [Provisioning](06-provisioning.md). Cannot be combined with `mysql` on one host.

## MySQL

```yaml
mysql:
  version: "8.0"
  vendor_repo: false
```

- Installs Oracle MySQL (`mysql-server`, vendor repository on Rocky: `mysql-community-server`). The service is `mysql` on apt systems and `mysqld` on Rocky.
- `vendor_repo: true` uses `repo.mysql.com` (`mysql-8.0`, `mysql-8.4-lts` or `mysql-innovation`, derived from `version`).
- Debian 12 does not ship Oracle MySQL, use the vendor repository there.
- A matching `provisioning/mysql.yml` is applied after the installation. Users are created with `caching_sha2_password`. See [Provisioning](06-provisioning.md).
- Cannot be combined with `mariadb` on one host. The check fails before anything is installed.
- Changing from 8.0 to 8.4 is a major change and needs `allow_major_upgrade: true`. No data migration is performed.

## PostgreSQL

```yaml
postgresql:
  version: "16"
  vendor_repo: true
```

- `version` is the major version (`"16"`) or an exact version (`"16.4"`). One major version per host.
- Debian and Ubuntu install `postgresql-<major>` and `postgresql-client-<major>` and use the service `postgresql`. `vendor_repo: true` uses the PGDG repository.
- Rocky without `vendor_repo` enables the module stream `postgresql:<major>`, installs `postgresql-server` and initialises the cluster. With `vendor_repo: true` it disables the distribution module, installs `postgresql<major>-server` from PGDG, initialises the cluster with the PGDG setup script and uses the service `postgresql-<major>`.
- A matching `provisioning/postgresql.yml` is applied after the installation.
- Configuration (`postgresql.conf`, `pg_hba.conf`) goes into `data/` (Debian and Ubuntu: `/etc/postgresql/<major>/main/`) and is applied with `rollout_config_behavior`, for example `systemctl reload postgresql`.

## Users

Manages Linux groups and user accounts. The library needs no `version` and is applied by `install_server_libs`.

```yaml
users:
  remove_unlisted: true
  update_passwords: true
  groups:
    deploy:
      gid: 2500
  accounts:
    alice:
      uid: 2501
      comment: Alice Example
      shell: /bin/bash
      groups: [deploy, docker]
      admin: true
      password:
        environmentData: ALICE_PASSWORD
      ssh_keys:
        - ssh-ed25519 AAAAC3Nza... alice@laptop
      sudo:
        nopasswd: true
        commands: [/usr/bin/systemctl]
    backup:
      system: true
      shell: /usr/sbin/nologin
      home: /var/backups/backup
    bob:
      locked: true
    carol:
      state: absent
      remove_home: true
```

| Key | Default | Effect |
|---|---|---|
| `groups.<name>.gid`, `.system` | auto, `false` | Group with a fixed id, or a system group. |
| `accounts.<name>.uid` | auto | Fixed user id. |
| `comment`, `shell`, `home`, `create_home`, `system` | system defaults | Passed to the account. |
| `group` | private group with the user name | Primary group. |
| `groups` | none | Supplementary groups. Groups are added, never removed. The groups must exist, list `users` after the library that creates them (for example `docker`). |
| `admin` | `false` | Adds the administrator group: `sudo` on Debian and Ubuntu, `wheel` on Rocky. |
| `password` | not touched | Exactly one of `stringData`, `base64Data`, `environmentData` (read on the controller) or `hash` (a ready `$6$...` value). |
| `locked` | not touched | Locks the password login. Cannot be combined with `password`. |
| `ssh_keys` | not touched | List of public keys. The whole `~/.ssh/authorized_keys` is written, so keys added by hand are removed. `[]` removes all keys. |
| `sudo` | none | `true` or `{nopasswd, commands, runas}`. Written to `/etc/sudoers.d/baremetalspray-<user>` and checked with `visudo`. Removing the key removes the file. |
| `state` | `present` | `absent` deletes the account. `remove_home: true` deletes the home directory too. |

Library level switches:

| Key | Default | Effect |
|---|---|---|
| `remove_unlisted` | `true` | Accounts and groups that this collection created earlier and that were removed from the file are deleted. Accounts it never managed are never touched. |
| `remove_home_on_removal` | `false` | Delete the home directory of accounts removed that way. |
| `update_passwords` | `true` | `false`: set a password only on creation. |

- Passwords are hashed on the server (SHA-512) with the salt of the stored hash, so repeated runs change nothing. Passwords never appear in logs.
- The account used for the Ansible connection and `root` are never removed.
- Names must match `[a-z_][a-z0-9_-]*` (up to 32 characters). Unknown keys are rejected.
- The list of managed accounts is kept in `/var/lib/baremetalspray/users.json`.
- `update_server_libs` does not touch users.

## Alloy

```yaml
alloy:
  version: "1.11"
  rollout_config_behavior:
    - alloy fmt /etc/alloy/config.alloy > /dev/null
    - systemctl restart alloy
```

Set `version` to a release available in the Grafana repository. The repository is set up by default;
use `vendor_repo: false` if you manage it yourself. Put the configuration in
`servers/<host>/data/etc/alloy/config.alloy` and run `rollout_server_config`.

## Cron jobs

`libraries.yml` installs cron (`version` is optional):

```yaml
cron: {}
```

One file per server user, in classic crontab format (five time fields, no user column):

```
servers/<host>/crontabs/
  root
  www-data
```

```
MAILTO=""
30 3 * * * find /tmp -type f -mtime +7 -delete
```

- `install_server_libs` installs each file with `crontab -u <user>`, so it ends up in `/var/spool/cron`.
- The file is the source of truth: it replaces the whole crontab of that user. A previously existing
  crontab is saved once to `/var/lib/baremetalspray/crontabs/<user>.orig`.
- Deleting a file removes that managed crontab (`remove_unlisted_crontabs: false` keeps it).
  Users that never had a file are not touched.
- The user must exist. `crontab` rejects invalid files and keeps the old one.
- Changes are applied by `install_server_libs`, not by `update_server_libs`.
- In check mode the crontab is not changed. Cron must already be installed for check mode to work.

## Docker

Installs Docker Engine, containerd, the buildx plugin and the compose plugin (no Docker Desktop).

```yaml
docker:
  version: "29.0.4"
  containerd_version: "2.4.2-4~debian.12~bookworm"
  buildx_version: "0.30.1-1~debian.12~bookworm"
  compose_version: "2.40.3-1~debian.12~bookworm"
  vendor_repo: true
  allow_downgrade: true
  users:
    - deploy
  docker_compose_paths:
    - /var/www/
  docker_compose_rollout_behavior:
    - docker compose stop
    - docker compose up -d
```

- `version` pins `docker-ce`; `cli_version` pins `docker-ce-cli` (defaults to `version`).
- `containerd_version`, `buildx_version` and `compose_version` are optional; without them the latest package is installed.
- `vendor_repo` defaults to `true` for Docker and configures the official Docker repository.
- `users` are added to the `docker` group.
- Updates, major upgrade protection and downgrades follow the regular `allow_major_upgrade` and `allow_downgrade` keys.

### Compose rollout

`rollout_server_config` looks for compose files (`compose*.y*ml`, `docker-compose*.y*ml`) up to `config_compose_depth` (default 2) directory levels below every entry of `docker_compose_paths`. For every directory found, the commands of `docker_compose_rollout_behavior` run in order inside that directory and every command must succeed before the next one starts.

- A project only runs again when one of its compose files or `.env` files changed (stamp under `/var/lib/baremetalspray/config/compose`).
- Before any command runs, `docker compose config -q` validates the project (`config_compose_validate`, default `true`), so a broken file never stops a running stack.
- A failed run leaves no stamp, so the next run retries it.
- `-e config_compose_force_rollout=true` runs all projects regardless of changes.
- Skipped in check mode.

## PHP

Manages several PHP and PHP-FPM versions side by side. `php` needs no top-level `version`; every entry in `installations` carries its own.

```yaml
php:
  vendor_repo: true
  allow_downgrade: false
  installations:
    - version: "8.3"
      extensions: [mysql, mbstring, xml, zip, gd, intl]
      extra_extensions: [redis]
      default: true
    - version: "8.4.1"
      fpm: true
      cli: true
      extensions: [mysql, mbstring]
  rollout_config_behavior:
    - php-fpm8.3 -t
    - systemctl reload php8.3-fpm
    - php-fpm8.4 -t
    - systemctl reload php8.4-fpm
```

- `version` is a quoted `X.Y` or `X.Y.Z`. Each minor version may appear once. Settings of the top level (`vendor_repo`, `allow_downgrade`, `allow_major_upgrade`, `major_version_parts`) can be overridden per installation.
- `cli` and `fpm` default to `true`. The pinned packages are `common`, `cli`, `fpm` and everything in `extensions`, all at the given version.
- `extra_extensions` are installed without a version pin, for extensions with their own version number such as `redis` or `imagick`.
- `default: true` makes the installation the `php` command (`update-alternatives` on Debian and Ubuntu, `phpXY-syspaths` on Rocky). Only one installation may set it.
- Debian and Ubuntu use `phpX.Y-*` packages and services (`php8.3-fpm`, configuration below `/etc/php/8.3`), from the Sury repository on Debian and the Ondrej PPA on Ubuntu.
- Rocky uses Remi (`php83-php-*`, service `php83-php-fpm`, configuration below `/etc/opt/remi/php83`). `mysql` maps to `mysqlnd` and extensions that Remi ships inside `php-common` are skipped.
- Configuration stays classic: put `php-fpm.conf`, pool files such as `www.conf`, `php.ini` and `conf.d/*.ini` into `data/` (Debian and Ubuntu: `/etc/php/8.3/fpm/...`, Rocky: `/etc/opt/remi/php83/...`) and apply them with `rollout_config_behavior`.
- Installations that are removed from the list are not uninstalled.

## Redis, Valkey and DragonflyDB

```yaml
redis:
  version: "7.4"
  vendor_repo: true
  port: 6379
  rollout_config_behavior:
    - systemctl restart redis-server
valkey:
  version: "8.0"
dragonflydb:
  version: "1.34"
```

- Packages: `redis-server` and `redis-tools` (Rocky: `redis`), `valkey-server` and `valkey-tools` (Rocky: `valkey`, in AppStream of Rocky 10), `dragonfly`. All three listen on port 6379 by default, so run only the ones you need on one host or move one with its configuration file.
- `vendor_repo` for Redis uses `packages.redis.io` (the repository lists Rocky 8 and 9 only) and for DragonflyDB `packages.dragonflydb.io` (default `true`). The apt repository of DragonflyDB only carries the latest version. Valkey has no vendor repository.
- Configuration stays classic: ship `redis.conf`, `valkey.conf` or the DragonflyDB flag file `/etc/dragonfly/dragonfly.conf` in `data/` and apply it with `rollout_config_behavior`. For DragonflyDB the role installs a systemd drop-in so that the service reads that flag file.
- The roles create an ACL file (`/etc/redis/users.acl`, `/etc/valkey/users.acl`, `/var/lib/dragonfly/users.acl`, override with `acl_file`) and add `aclfile` (DragonflyDB: `--aclfile=`) to the configuration if it is missing. Disable that with `manage_aclfile: false`. If you ship your own configuration file, it has to contain the same line, and it must not contain `user` or `requirepass` entries.
- `port` and `unix_socket` tell the provisioning where to connect (default `127.0.0.1:6379`).

### Provisioning users

Files in `servers/<host>/provisioning/`: `redis.yml`, `valkey.yml`, `dragonflydb.yml` (also `dragonfly.yml`), applied like the database files: automatically after `install_server_libs` and with `provision_services`.

```yaml
users:
  default:
    password:
      environmentData: REDIS_ADMIN_PASSWORD
  app:
    password:
      environmentData: REDIS_APP_PASSWORD
    permissions:
      keys: ["app:*"]
      readKeys: ["shared:*"]
      writeKeys: ["queue:*"]
      channels: ["events:*"]
      commands: ["+@read", "+@write", "-@dangerous"]
  metrics:
    password:
      stringData: secret
    permissions:
      readKeys: ["*"]
      commands: ["+info", "+ping"]
behavior:
  remove_users: true
  update_passwords: true
  protected_users: []
```

- The user `default` is the administrator. It is used for the connection, never deleted, and keeps full access when it has no `permissions`. If the file sets a password for it, that password is also used to log in, so rotate an existing admin password manually first.
- Password: exactly one of `stringData`, `base64Data`, `environmentData`, or `nopass: true`. `environmentData` is read on the Ansible controller. `secret_store_ref` is not implemented.
- `permissions`: `keys`, `readKeys` (`%R~`), `writeKeys` (`%W~`), `channels` and `commands` (ACL rules, default `+@all`). Everything not listed is denied. `enabled: false` disables a user.
- `remove_users` deletes users that are not listed, `update_passwords: false` sets passwords on creation only.
- Changes are saved with `ACL SAVE`. In check mode a temporary probe user is created and removed again to compare the rules.
- Users are compared by the resulting ACL rules, so repeated runs change nothing.

## Firewall, iptables, AppArmor and SELinux

These libraries need no `version`.

### firewall

Backend `ufw` on Debian and Ubuntu, `firewalld` on Rocky (override with `backend`).

```yaml
firewall:
  backend: ufw
  enabled: true
  allow_ssh: true
  default_incoming: deny
  default_outgoing: allow
  remove_unlisted_rules: true
  rules:
    - port: 80
      proto: tcp
    - port: 443
      proto: tcp
      source: 10.0.0.0/8
    - port: 8000:8100
      proto: udp
    - port: 25
      action: deny
```

- The SSH port (`ansible_port`, default 22) is always allowed when `allow_ssh` is true.
- With `remove_unlisted_rules`, ufw rules not in the list are deleted. firewalld only removes unlisted ports, never services or rich rules.
- firewalld additionally supports `zone` and `services`.
- Cannot be combined with `iptables`.

### iptables

Installs `iptables-persistent` (Debian) or `iptables-services` (Rocky) and enables persistence. Provide the rules as `data/etc/iptables/rules.v4` (Rocky: `data/etc/sysconfig/iptables`) and apply them with `rollout_config_behavior`, for example `iptables-restore --test < /etc/iptables/rules.v4` followed by `netfilter-persistent reload`.

### apparmor

Debian and Ubuntu only.

```yaml
apparmor:
  profiles:
    usr.sbin.nginx: enforce
    usr.bin.man: complain
    usr.sbin.cups-browsed: disable
```

### selinux

Rocky only.

```yaml
selinux:
  state: enforcing
  booleans:
    httpd_can_network_connect: true
  ports:
    - { port: 8080, proto: tcp, type: http_port_t }
  fcontexts:
    - { target: "/srv/app(/.*)?", type: httpd_sys_content_t }
```

A host with SELinux disabled is never switched on automatically, because that requires a relabel and a reboot.

Docker publishes ports through its own iptables chains and bypasses ufw and firewalld rules. Restrict container ports with rules in the `DOCKER-USER` chain or bind them to `127.0.0.1`.
