# Security model

## Trust boundaries

- The **repository** is trusted: whoever can change `servers/` can change what runs as root on the servers. Protect it like a deployment key.
- The **controller** holds secrets only transiently (environment variables, vault password) and passes them to the server over SSH.
- The **server** receives root level changes. The collection requires `become`.

## Secrets

| Source | Where it lives | Notes |
|---|---|---|
| `environmentData` | environment of the controller | Recommended, nothing in the repository. |
| ansible-vault | encrypted files in `data/` and vars | Needs `deploy_method: ansible`. |
| `stringData` / `base64Data` | repository | Convenient for tests only. Base64 is not encryption. |

Tasks that handle passwords use `no_log`, SQL is sent through standard input and the Redis protocol is spoken over a socket, so passwords do not show up in logs or process lists.

## Safe defaults

- A major upgrade or a downgrade is refused unless explicitly allowed.
- `server.yml` must match the real server.
- Provisioning refuses unknown keys, empty passwords and invalid names. System accounts and system databases are always protected.
- Configuration commands run in order and stop at the first failure.
- User management never removes `root` or the connection account, hashes passwords on the server with the stored salt, validates sudo rules with `visudo` before installing them and rejects malformed SSH keys.
- Firewall rules always keep the SSH port open (`allow_ssh`), and the SELinux role never switches on a host that has SELinux disabled.

## Network exposure

The key-value stores and databases are provisioned over the local socket or `127.0.0.1`. The collection does not open ports on its own. The `firewall` library only applies the rules you list, and Docker bypasses ufw and firewalld, so bind container ports to loopback or use the `DOCKER-USER` chain.

## What the collection does not do

No backups, no secret rotation of unmanaged accounts, no TLS configuration for services, no intrusion detection. Add those through `data/` and `rollout_config_behavior`.
