# Provisioning model

## Declarative reconciliation

A provisioning file is the **complete** description of the content of a service: databases, users and permissions. The module reads the current state from the server, compares it with the file and applies only the difference, including **removing** what is not listed. After a successful run the server matches the file; a second run changes nothing.

This makes the repository the source of truth and removes configuration drift, but it is destructive by design. The safeguards are the `behavior` switches, the protected system objects, `--check` and the printed list of actions.

## Modules instead of Python drivers

`db_provision` talks to the database through the CLI (`mariadb`, `mysql`, `psql`) on the server and needs no Python database drivers there. SQL goes through standard input, so passwords never appear in process lists. `kv_provision` speaks the Redis protocol (RESP) directly over TCP or a unix socket.

## Engines

| Engine | Admin connection | Compare passwords by |
|---|---|---|
| MariaDB | `root` via unix socket | `mysql_native_password` hash |
| MySQL | `root` via socket (optionally with the admin password) | `caching_sha2_password`: the SHA-256 crypt hash is recomputed with the stored salt |
| PostgreSQL | `postgres` system user | SCRAM-SHA-256: recomputed with the stored salt and iterations |
| Redis, Valkey, DragonflyDB | `default` user over the network port | ACL rule strings, normalised by the server |

Comparing hashes instead of rewriting passwords is what makes repeated runs report no change.

## Redis style ACL normalisation

The server rewrites ACL rules into its own canonical form (`allkeys` becomes `~*`, rules are reordered). To avoid reimplementing that, the module creates a temporary probe user with the wanted rules, reads the canonical form and compares it with the existing user. The probe user is deleted again.

## Passwords

One of three sources per user: inline (`stringData`), Base64 (`base64Data`, obfuscation only) or an environment variable on the controller (`environmentData`). A secret store reference is reserved but not implemented. Environment variables are read on the controller, so secrets never have to be in the repository.

## Order of operations (databases)

1. Create or alter databases.
2. Drop users that are not listed (before their databases, so no dangling grants).
3. Drop databases that are not listed.
4. Create users or change passwords.
5. Reconcile grants.
6. Set the admin password last.

## Limits

Provisioning does not create schemas, tables or data, does not manage replication and does not handle roles or groups other than direct grants.
