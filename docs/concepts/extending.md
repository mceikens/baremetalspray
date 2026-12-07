# Extending the collection

## Add a library

1. Create `roles/<name>/` (hyphens in the key become underscores). Use `roles/nginx` as the template.
2. Files:
   - `meta/main.yml`: author, license, `dependencies: []`.
   - `defaults/main.yml`: `<name>_package_names` (used by the version check) and `<name>_major_parts`.
   - `tasks/check.yml`: include `mceikens.baremetalspray.package` with `tasks_from: check`.
   - `tasks/main.yml`: repository (optional), install through the `package` role, service.
   - `tasks/update.yml`: include `main.yml`.
   - `tasks/repo_apt.yml` and `tasks/repo_dnf.yml` when a vendor repository exists.
3. If the library needs no version, add its key to `versionless_libs` in `playbooks/install_server_libs.yml` and make `check.yml` and `update.yml` a `meta: noop`.
4. Document it in `docs/user-guide/03-libraries-reference.md`.

The package role is called with `package_name`, `package_version` and `package_downgrade`. It selects the package manager and fails with a list of available versions when the version is missing.

## Add provisioning for a service

1. Write `roles/<name>/tasks/provision.yml` that includes the `provision` role with `provision_engine: <engine>`.
2. Add the file names to `provision_file_names` in `install_server_libs.yml` and the service to `provision_roles` in `provision_services.yml`.
3. For a new engine extend `plugins/modules/db_provision.py` (a class with `apply`) or reuse `kv_provision` for Redis compatible servers.

## Conventions

- All text, messages and documentation in English.
- No explanatory code comments; use clear task names.
- No dependency on other collections.
- State files go to `/var/lib/baremetalspray`.
- Fully qualified role names inside the collection: `mceikens.baremetalspray.<role>`.

## Testing

Test with a local inventory (`ansible_connection=local`), build and install the collection into a temporary `ANSIBLE_COLLECTIONS_PATH`, and run each playbook twice: the second run must report no change. For package logic a local fake apt repository built with `dpkg-deb` and `dpkg-scanpackages` allows version and downgrade tests without network access.

## Release

Raise `version` in `galaxy.yml`, tag the commit (`v1.1.0`) and reference the tag in the consuming `requirements.yml`.
