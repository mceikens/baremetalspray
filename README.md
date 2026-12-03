# BareMetalSpray

BareMetalSpray is inspired by [Kubespray](https://github.com/kubernetes-sigs/kubespray). It provides a simple and consistent way to manage traditional Linux servers using Ansible.

With BareMetalSpray, you can install and manage server packages and libraries based on declarative host-specific definitions. Configuration management is also supported. Configuration files can be transferred either directly using Ansible or through traditional TAR archives.

Each library can define its own behaviour, including configuration deployment, validation tests, and service reload or restart actions.

The goal of this project is to provide an easy-to-use solution for managing traditional Linux servers according to GitOps principles. Server configurations and installed libraries are defined in version-controlled files, making infrastructure changes reproducible and easy to maintain.

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Repository Structure](#repository-structure)
- [Server Configuration](#server-configuration)
- [Library Configuration](#library-configuration)
- [Package Version Management](#package-version-management)
- [Host Selection](#host-selection)
- [Configuration Directory](#configuration-directory)
- [Adding a New Library](#adding-a-new-library)
- [Versioning and Releases](#versioning-and-releases)

## Features

- Declarative server configuration
- Host-specific package and library management
- Support for Rocky Linux, Debian, and Ubuntu
- Support for DNF, APT, and YUM package managers
- Package version management
- Optional vendor repositories
- Configuration file deployment
- Support for TAR-based configuration transfers
- Library-specific test and reload actions
- Selective host execution
- GitOps-oriented infrastructure management

## Requirements

- Ansible
- Ansible Core compatible with the modules and distributions used by the collection
- SSH access to the target servers
- Appropriate privileges on the target servers (usually root or sudo access)

## Installation

To use BareMetalSpray in your own Ansible repository, create a `requirements.yml` file with the following content:

```yaml
collections:
  - name: mceikens.baremetalspray
    source: https://github.com/mceikens/baremetalspray.git
    type: git
    version: v1.0.0
```

Install the collection using Ansible Galaxy:

```bash
ansible-galaxy collection install -r requirements.yml
```

You can also install a specific version manually:

```bash
ansible-galaxy collection install git+https://github.com/mceikens/baremetalspray.git,v1.0.0
```

## Usage

After installing the collection, you can execute the included playbooks directly.

For example:

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs
```

Alternatively, you can include the playbook in your own playbooks:

```yaml
---
- name: Install server libraries
  ansible.builtin.import_playbook: mceikens.baremetalspray.install_server_libs
```

This allows you to integrate BareMetalSpray into your existing Ansible workflows.

## Repository Structure

Your own Ansible repository should have the following structure:

```text
inventory.yml
requirements.yml
servers/
  <hostname-as-defined-in-inventory>/
    server.yml
    libraries.yml
```

Each server has its own directory containing its operating system configuration and the libraries that should be installed.

Example:

```text
inventory.yml
requirements.yml
servers/
  web01/
    server.yml
    libraries.yml
  db01/
    server.yml
    libraries.yml
```

## Server Configuration

The `server.yml` file defines the operating system and package manager used by the target server.

Example:

```yaml
os:
  distribution: Rocky   # Rocky | Debian | Ubuntu
  version: "10"

package_manager: dnf    # dnf | apt | yum
```

Supported distributions:

| Distribution | Package Manager |
|---|---|
| Rocky Linux | DNF |
| Debian | APT |
| Ubuntu | APT |

YUM is also accepted as a package manager. Its tasks use the DNF implementation.

## Library Configuration

The `libraries.yml` file defines which libraries and packages should be installed on a specific server.

Example:

```yaml
nginx:
  version: "1.30"
  vendor_repo: true

mariadb:
  version: "11.8"
```

Each library can define its desired version and additional configuration options.

The library-specific roles handle the actual installation and configuration.

## Package Version Management

BareMetalSpray supports both minor-version and exact-patch-version specifications.

Examples:

- `"1.30"` installs the latest available version within the 1.30.x release series.
- `"1.30.1"` requests exactly version 1.30.1.

The actual behaviour depends on the available package repositories and the implementation of the respective library role.

### Vendor Repositories

Distribution repositories often provide only a limited selection of package versions.

To use the official vendor repository instead, set:

```yaml
nginx:
  version: "1.30"
  vendor_repo: true
```

This allows the library role to configure and use the vendor-provided package repository.

### Downgrades

Package downgrades can be explicitly enabled using:

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs \
  -e package_allow_downgrade=true
```

**Important:** Downgrading database software, especially MariaDB, can cause data compatibility issues. Always create a backup before performing a downgrade. MariaDB data directories are not necessarily compatible with older versions.

### Legacy Systems

CentOS 7 and systems relying exclusively on legacy YUM implementations are not supported by current Ansible versions.

## Host Selection

BareMetalSpray supports selective execution.

You can use Ansible's built-in `--limit` option to restrict execution to specific hosts:

```bash
ansible-playbook -i inventory.yml \
  mceikens.baremetalspray.install_server_libs \
  --limit web01
```

Alternatively, you can use the `target_hosts` variable to select hosts based on their organization key:

```bash
ansible-playbook -i inventory.yml \
  mceikens.baremetalspray.install_server_libs \
  -e target_hosts=orgaKey
```

The exact selection behaviour depends on the inventory and the implementation of the BareMetalSpray playbooks.

## Configuration Directory

By default, BareMetalSpray expects the `servers/` directory to be located next to your inventory file.

If your configuration directory is located elsewhere, you can specify a custom path using the `servers_dir` variable:

```bash
ansible-playbook -i inventory.yml \
  mceikens.baremetalspray.install_server_libs \
  -e servers_dir=/path/to/servers
```

## Adding a New Library

New libraries can be integrated by creating a dedicated role.

1. Create a new role directory:

   ```text
   roles/<library_name>/
   ```

2. Create the main task file:

   ```text
   roles/<library_name>/tasks/main.yml
   ```

3. Implement the installation and configuration logic.

   Use the existing package role:

   ```yaml
   - name: Install package
     ansible.builtin.include_role:
       name: mceikens.baremetalspray.package
     vars:
       package_name: nginx
       package_version: "1.30"
   ```

   Refer to the existing `roles/nginx` implementation as a template.

4. Add the new library to the appropriate library configuration.

   For example:

   ```yaml
   nginx:
     version: "1.30"
   ```

5. Implement any library-specific configuration deployment, validation, and reload actions required.

6. Increase the collection version in `galaxy.yml` and create a corresponding Git tag.

## Versioning and Releases

BareMetalSpray follows versioned releases.

When making changes:

1. Update the version in `galaxy.yml`.
2. Commit the changes.
3. Create a Git tag matching the collection version (for example, `v1.0.1`).
4. Update the version in your consuming repository's `requirements.yml` when you want to use the new release.

Example:

```bash
git tag v1.0.1
git push origin v1.0.1
```

This ensures that consuming repositories can install a specific, reproducible version of BareMetalSpray.