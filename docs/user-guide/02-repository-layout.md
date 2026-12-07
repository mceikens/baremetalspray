# Repository layout

```
inventory.yml
requirements.yml
servers/
  <hostname as in the inventory>/
    server.yml
    libraries.yml
    data/
    provisioning/
    crontabs/
```

Only `server.yml` and `libraries.yml` are required. If `servers/` is not next to the inventory, pass `-e servers_dir=/path/to/servers`.

## Selecting hosts

The playbooks run on `all` hosts of the inventory. Narrow the selection with `--limit web01` or `-e target_hosts=orgaKey` (a group name). The folder name below `servers/` must equal the inventory hostname.

## server.yml

```yaml
os:
  distribution: Rocky
  version: "10"
package_manager: dnf
deploy_method: ansible
```

| Key | Values | Meaning |
|---|---|---|
| `os.distribution` | `Rocky`, `Debian`, `Ubuntu` | Compared with the gathered facts of the server. |
| `os.version` | quoted string | `"10"` matches 10 and 10.1. `"24.04"` matches Ubuntu 24.04. |
| `package_manager` | `dnf`, `apt`, `yum` | `yum` uses the dnf tasks. |
| `deploy_method` | `ansible` (default), `tar` | How `data/` is transferred. See [Configuration rollout](05-configuration-rollout.md). |

If the file does not match the server (wrong distribution, wrong version or wrong package manager) the run stops before anything is changed.

## libraries.yml

A mapping of library name to its settings. See the [Library reference](03-libraries-reference.md). The order of the file is the order of installation.

## data/

Files that are copied to the server, relative to `/`. `data/etc/nginx/nginx.conf` becomes `/etc/nginx/nginx.conf`. Vault encrypted files are supported with `deploy_method: ansible`.

## provisioning/

One file per service, for example `mariadb.yml`, `mysql.yml`, `postgresql.yml`, `redis.yml`, `valkey.yml`, `dragonflydb.yml`. See [Provisioning](06-provisioning.md).

## crontabs/

One file per server user in classic crontab format, for example `crontabs/root`. See the cron section of the [Library reference](03-libraries-reference.md).

## State on the server

Everything the collection remembers is stored in `/var/lib/baremetalspray`: stamp files of the last successful configuration rollout, the compose rollout stamps and the saved original crontabs.
