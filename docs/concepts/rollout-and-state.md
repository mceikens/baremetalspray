# Rollout and state

## Principle

A rollout is idempotent when running it twice has the same effect as running it once, and cheap when nothing changed. The collection uses **stamp files** to remember the last successful rollout.

## Configuration rollout

1. Files under `data/` are transferred. The result tells whether any file changed.
2. For each library a stamp value is calculated: the checksums of all files under `data/` and the command list of the library, hashed with SHA-256.
3. The commands run when files changed, the stamp differs from the stored one, or no stamp exists.
4. The stored stamp is **removed before** the commands run and **written after** all commands succeeded. A failure at any command leaves no stamp, so the next run repeats the commands.

```
stamp exists and equals calculated value  →  skip
otherwise                                  →  delete stamp, run commands in order, write stamp
```

The stamp covers all of `data/`, so a change to any file triggers every library's commands. That is intentional: it is simple and safe, at the price of extra reloads.

## Docker Compose rollout

Same idea per project directory. The stamp covers the compose files, the `.env` files and the command list of that directory only, stored below `/var/lib/baremetalspray/compose/`. A compose file is validated with `docker compose config -q` before any command runs, so a syntax error never stops a running stack.

## Deploy methods

- `ansible`: per-file copy, checksum comparison by Ansible.
- `tar`: local archive, extracted on the server with a comparison step so only changed files are replaced.

Both give the same result. `tar` trades per-file semantics (vault, check mode) for speed with many files.

## Crontabs

Each file under `crontabs/` replaces the whole crontab of that user via `crontab -u`. The original is saved once to `/var/lib/baremetalspray/crontabs/<user>.orig`. The file is therefore the source of truth: a manual edit on the server is overwritten.

## Why stamps and not handlers

Handlers run only within one play and are lost when a play fails after a change. A stamp survives failures and separate runs, which is what operations need: "was the last configuration really applied completely?"
