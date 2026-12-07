# Design decisions and limitations

## Decisions

| Decision | Reason |
|---|---|
| Data driven: one folder per host | Reviews, history and copy-paste of servers work with plain files. |
| Role per library, dynamic include | New libraries need no change in the playbooks. |
| Check phase before any change | A forbidden major upgrade must not leave a half installed system. |
| Quoted string versions | `8.10` as a number becomes `8.1`. |
| `install` and `update` differ in downgrade default | Install is conservative, update makes the server equal to the file. |
| Stamps instead of handlers | They survive failed runs. |
| CLI and protocol based modules | No Python drivers on the servers, passwords stay out of process lists. |
| No collection dependencies | One install step, no breakage from third parties. |
| Provisioning deletes unlisted objects | The file is the source of truth. The switches in `behavior` relax it. |
| Users: remove only what the collection created | The list of managed accounts in `/var/lib/baremetalspray/users.json` lets the file be the source of truth without ever deleting accounts that were created by someone else. |
| Configuration is classic files in `data/` | The native configuration files remain the interface for nginx, Apache, PHP, Redis and others; the collection does not invent a second configuration language. |

## Known limitations

- Rocky and dnf paths, firewalld, SELinux, AppArmor, iptables, the PHP, Docker, Redis, DragonflyDB and MySQL vendor repositories could not be exercised against the real third party repositories during development. Treat them as untested until you have run them once on a throw-away server.
- PHP installations and Docker components removed from `libraries.yml` are not uninstalled.
- There is no rollback for configuration rollouts.
- MySQL and MariaDB cannot be installed on the same host; Redis, Valkey and DragonflyDB share the default port.
- DragonflyDB's apt repository only carries the latest release, older versions need a manual download.
- Provisioning does not manage schemas, tables or replication.
- Only one PostgreSQL major version per host.
