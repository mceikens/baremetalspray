# Provisioning

Provisioning reconciles the content of a service with a description in your repository. It exists for MariaDB, MySQL, PostgreSQL, Redis, Valkey and DragonflyDB.

> **Warning:** The file is the source of truth. By default, databases (including their data) and users that are not listed are **deleted**, also during `install_server_libs`. Create a backup and review with `--check` first.

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.provision_services --limit db01 --check
ansible-playbook -i inventory.yml mceikens.baremetalspray.provision_services --limit db01
```

## Files

Files live in `servers/<host>/provisioning/` and end in `.yml` or `.yaml`.

| Library | File names |
|---|---|
| `mariadb` | `mariadb` |
| `mysql` | `mysql` |
| `postgresql` | `postgresql`, `postgres`, `postgre` |
| `redis` | `redis` |
| `valkey` | `valkey` |
| `dragonflydb` | `dragonflydb`, `dragonfly` |

`install_server_libs` applies the matching file right after installing that library. No file means no provisioning. `provision_services` applies all files without installing anything. A file name that does not belong to a known service, or two files for the same service, stop the run.

> Earlier versions treated `mysql.yml` as an alias for MariaDB. `mysql.yml` now belongs to the `mysql` library. Rename the file to `mariadb.yml` for MariaDB servers.

## Databases: MariaDB, MySQL and PostgreSQL

```yaml
databases:
  shop:
    charset: utf8mb4
    collation: utf8mb4_unicode_ci

users:
  root:
    password:
      environmentData: DB_ROOT_PASSWORD
  shop_app:
    host: "%"
    password:
      environmentData: SHOP_DB_PASSWORD

permissions:
  shop_app:
    shop:
      permissions:
        - SELECT
        - INSERT
        - UPDATE
        - DELETE

behavior:
  remove_databases: true
  remove_users: true
  revoke_permissions: true
  update_passwords: true
  protected_databases: []
  protected_users: []
```

- `databases`, `users` and `permissions` are required (empty: `{}`).
- Password: exactly one of `stringData`, `base64Data` or `environmentData`. `environmentData` is read from the environment of the Ansible controller. Base64 is not encryption, protect secrets with ansible-vault. `secret_store_ref` is not implemented.
- All privileges: `"*"` (quoted, otherwise it is invalid YAML).
- Admin: the user `root` (PostgreSQL: `postgres`, `root` is accepted as an alias). The admin is never deleted and needs no permissions. Listing it sets its password.
- Always protected: system databases, `root`, `mariadb.sys`, `mysql.sys`, `mysql.session`, `mysql.infoschema`, `mysql`, `debian-sys-maint`, `postgres`, `pg_*`.
- `host` per user (MariaDB and MySQL), default `localhost`. `charset` and `collation` apply on creation and alter an existing database on difference.

### Engine specifics

| | MariaDB | MySQL | PostgreSQL |
|---|---|---|---|
| Connection | local `root` via socket | local `root` via socket. If the admin password is listed and the socket login is refused, the password is used. | system user `postgres` through `runuser` and `psql` |
| Password storage | `mysql_native_password` | `caching_sha2_password` | SCRAM-SHA-256 |
| Admin password | `root` keeps unix socket and also accepts the password | `root` switches to the password (MySQL cannot combine both) | `postgres` role password |
| Not supported | Oracle MySQL | MariaDB | PostgreSQL older than 13 |

PostgreSQL: table privileges apply to schema `public`, default privileges apply to tables created by `postgres`, `DROP` cannot be granted (tied to ownership), PUBLIC loses its privileges on managed databases.

MySQL: because the password hash contains a random salt, the module recomputes the hash with the stored salt to find out whether a password is current. A changed password is detected without ever being logged.

### behavior

| Key | Default | Effect |
|---|---|---|
| `remove_databases` | `true` | Delete databases that are not listed. |
| `remove_users` | `true` | Delete users that are not listed. |
| `revoke_permissions` | `true` | Revoke surplus privileges. `false`: only add (PostgreSQL: PUBLIC, elevated attributes and memberships also stay). |
| `update_passwords` | `true` | Update passwords of existing users including the admin. `false`: set on creation only. |
| `protected_databases` | `[]` | Never deleted. |
| `protected_users` | `[]` | Never deleted. |

## Key-value stores: Redis, Valkey and DragonflyDB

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
behavior:
  remove_users: true
  update_passwords: true
  protected_users: []
```

- `users` is required. There are no databases and no separate permission section.
- The user `default` is the administrator. It is used for the connection, never deleted, and keeps full access when it has no `permissions`. If the file sets a password for it, that password is also used to log in, so rotate an existing admin password by hand first.
- Password: one of `stringData`, `base64Data`, `environmentData`, or `nopass: true`.
- `permissions`: `keys`, `readKeys` (`%R~`), `writeKeys` (`%W~`), `channels` and `commands` (ACL rules, default `+@all`). Everything not listed is denied. `enabled: false` disables a user.
- Users are compared by the resulting ACL rules, so repeated runs change nothing. The changes are saved with `ACL SAVE`, which needs the ACL file that the library roles configure.
- In check mode a temporary probe user is created and removed again.

## Reading the result

The playbook prints the list of actions (`Create user: ...`, `REMOVE database: ...`). An empty list means nothing had to change. Passwords never appear in the output.
