# baremetalspray

Ansible collection `mceikens.baremetalspray` to install, update, configure and provision servers from a folder per host in your own repository. Repository: https://github.com/mceikens/baremetalspray.git

```
servers/<host>/{server.yml, libraries.yml, data/, provisioning/, crontabs/}
```

| Playbook | Purpose |
|---|---|
| `install_server_libs` | Install the libraries from `libraries.yml`. |
| `update_server_libs` | Bring installed libraries to the versions in `libraries.yml`. |
| `rollout_server_config` | Transfer `data/` and run `rollout_config_behavior`. |
| `provision_services` | Databases, users and permissions from `provisioning/`. |

## Libraries

| Area | Libraries |
|---|---|
| Web servers | `nginx`, `apache2` |
| PHP | `php` (several PHP and PHP-FPM versions side by side) |
| Databases | `mariadb`, `mysql`, `postgresql` |
| Key-value stores | `redis`, `valkey`, `dragonflydb` |
| Containers | `docker` with Docker Compose rollout |
| Monitoring | `alloy` |
| System | `users`, `cron`, `firewall`, `iptables`, `apparmor`, `selinux` |

Supported systems: Rocky Linux (dnf), Debian and Ubuntu (apt).

## Quick start

`requirements.yml`:

```yaml
collections:
  - name: git+https://github.com/mceikens/baremetalspray.git
    type: git
    version: v1.0.0
```

```bash
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs --limit web01
```

## Documentation

- [Documentation index](docs/README.md)
- User guide: [getting started](docs/user-guide/01-getting-started.md), [repository layout](docs/user-guide/02-repository-layout.md), [library reference](docs/user-guide/03-libraries-reference.md), [playbooks](docs/user-guide/04-playbooks.md), [configuration rollout](docs/user-guide/05-configuration-rollout.md), [provisioning](docs/user-guide/06-provisioning.md), [troubleshooting](docs/user-guide/07-troubleshooting.md)
- Concepts: [architecture](docs/concepts/architecture.md), [library lifecycle](docs/concepts/library-lifecycle.md), [rollout and state](docs/concepts/rollout-and-state.md), [provisioning model](docs/concepts/provisioning-model.md), [security model](docs/concepts/security-model.md), [extending](docs/concepts/extending.md), [design decisions and limitations](docs/concepts/design-decisions.md)

Examples: `examples/consumer`.

Author: MCEikens - Eike Drost <dialog@mceikens.de>
