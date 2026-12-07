# Troubleshooting

## The run stops with "server.yml does not match the server"

`server.yml` is compared with the facts of the server. Check `os.distribution`, `os.version` (quoted) and `package_manager`.

## "<library>: 'version' is missing or not a string"

Put the version in quotes: `version: "1.30"`. Without quotes YAML turns `8.10` into the number `8.1`.

## "X changes the major version. Blocked"

The installed version and the wanted version differ in the major part. Set `allow_major_upgrade: true` for that library, or change the number of version parts with `major_version_parts`. Nothing was installed.

## "X is a downgrade. Blocked"

Set `allow_downgrade: true`. Installing never downgrades by default, updating does.

## "<package> <version> is not available. Available: ..."

The configured repository does not offer the version. The message lists what it offers. Use `vendor_repo: true`, or choose another version. DragonflyDB's apt repository only carries the latest version.

## "mysql and mariadb both use the same data directory"

Configure only one of them on a host.

## Provisioning removes something that should stay

Add it to `protected_databases` or `protected_users`, or set `remove_databases` / `remove_users` to `false`. Always run with `--check` first.

## "Cannot connect as root" for MySQL

MySQL on Debian and Ubuntu uses the socket login for `root`. If a password was set earlier, list `root` with that password in `mysql.yml` so the module can connect.

## "cannot authenticate as the default user" for Redis, Valkey or DragonflyDB

The password of `default` in the file differs from the one on the server. Set the password on the server by hand once (`ACL SETUSER default ...`), then run the provisioning.

## "users were applied in memory but could not be saved"

The server has no ACL file configured. The library roles add `aclfile` automatically unless `manage_aclfile: false` is set, or your own configuration file lacks the line.

## Configuration commands run every time

The command failed on the previous run (no stamp exists), or a file under `data/` changes on every run. Use `--diff` to find it.

## Docker ports are reachable although the firewall blocks them

Docker publishes ports through its own iptables chains and bypasses ufw and firewalld. Bind ports to `127.0.0.1` or add rules to the `DOCKER-USER` chain.

## Check mode shows fewer changes than a real run

Rollout commands, service starts and some package-dependent steps do not run in check mode.

## "users: invalid account ..."

Names are lower case (`[a-z_][a-z0-9_-]*`), only the documented keys are allowed, `password` and `locked` cannot be combined, a password has exactly one source and every SSH key must be a valid public key line.

## A supplementary group does not exist

`groups` of an account must exist when the account is created. Create the group under `users.groups`, or list `users` after the library that installs it (for example `docker`).

## An account was deleted after I removed it from the file

That is `remove_unlisted: true`. Only accounts that the collection created itself are deleted, and the home directory is kept unless `remove_home_on_removal: true`.

## Keys I added by hand disappeared

`ssh_keys` writes the whole `authorized_keys`. Leave `ssh_keys` out to not manage the file.
