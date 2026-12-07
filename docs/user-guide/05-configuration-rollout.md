# Configuration rollout

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.rollout_server_config
```

Packages must already be installed. The playbook transfers everything under `servers/<host>/data/` relative to `/` and then runs the commands of `rollout_config_behavior` per library.

## What happens

1. Every file under `data/` is compared with the server and copied when different.
2. For every library with `rollout_config_behavior` the commands run **one after another**. The next command only starts after the previous one succeeded. The first failure aborts the host.
3. After success a stamp is stored in `/var/lib/baremetalspray/<library>.sha256`.

```yaml
nginx:
  version: "1.30"
  rollout_config_behavior:
    - nginx -t
    - service nginx reload
```

## When do the commands run

- A file under `data/` changed during this run, or
- the library entry (the command list) changed since the last successful run, or
- the last run failed (no stamp exists).

Force all commands with `-e config_force_rollout=true`.

## Things to know

- There is no rollback. If `nginx -t` fails, the new files are already on the server and the failing command runs again on the next run.
- Existing files keep owner and mode, new files belong to root. Use a command such as `chown` in `rollout_config_behavior` if you need other values.
- Nothing is deleted on the server. Removing a file from `data/` does not remove it from the server.
- Commands run through a shell on the server as root.
- In check mode no commands run.

## Deploy methods

Set `deploy_method` in `server.yml`.

| Method | Behaviour |
|---|---|
| `ansible` | Transfers each file with the copy module. Decrypts ansible-vault files. Best for few files and secrets. |
| `tar` | Packs `data/` locally, transfers it once and replaces only changed files. Faster for many files. New files take the local mode minus umask. Needs `tar` on the controller and `tar` and `bash` on the server. Does not support vault files and transfers nothing in check mode. |

## Docker Compose rollout

Libraries with `docker_compose_paths` and `docker_compose_rollout_behavior` (normally `docker`) run their commands inside every compose project below the paths during `rollout_server_config`. See the Docker section of the [Library reference](03-libraries-reference.md#docker) for details, validation and forcing.

## Cron jobs

`crontabs/<user>` files are applied by `install_server_libs`, not by this playbook. See the cron section of the [Library reference](03-libraries-reference.md#cron-jobs).

## Tips

- Keep secrets in ansible-vault encrypted files and use `deploy_method: ansible`.
- Always include a syntax test as the first command (`nginx -t`, `apache2ctl configtest`, `php-fpm8.3 -t`, `alloy fmt ...`) so a broken file never reaches the reload.
- Use `--check --diff` to see which files would change.
