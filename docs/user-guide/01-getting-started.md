# Getting started

`mceikens.baremetalspray` is an Ansible collection that installs, updates, configures and provisions bare-metal or virtual servers from a folder per host in **your** repository. The collection contains the logic, your repository contains only the description of your servers.

## Requirements

| Where | What |
|---|---|
| Controller | ansible-core 2.16 or newer, Python 3, SSH access to the servers. For `deploy_method: tar` also `tar`. |
| Servers | Rocky Linux (dnf), Debian or Ubuntu (apt), Python 3 for Ansible, root access (the playbooks use `become`). |
| Collections | None. The collection has no dependencies on other collections. |

CentOS 7 and plain yum are not supported by current Ansible.

## Install the collection

Add it to `requirements.yml` in your repository:

```yaml
collections:
  - name: git+https://github.com/mceikens/baremetalspray.git
    type: git
    version: v1.0.0
```

```bash
ansible-galaxy collection install -r requirements.yml
```

## Describe your first server

```
inventory.yml
requirements.yml
servers/
  web01/
    server.yml
    libraries.yml
```

`inventory.yml`:

```yaml
orgaKey:
  hosts:
    web01:
      ansible_host: 192.0.2.10
      ansible_user: root
      ansible_ssh_private_key_file: ~/.ssh/id_rsa
```

`servers/web01/server.yml` states which system you expect. The playbooks refuse to run when the real server is different.

```yaml
os:
  distribution: Ubuntu
  version: "24.04"
package_manager: apt
```

`servers/web01/libraries.yml` lists what must be installed:

```yaml
nginx:
  version: "1.28"
  vendor_repo: true
  rollout_config_behavior:
    - nginx -t
    - service nginx reload
firewall:
  rules:
    - port: 80
      proto: tcp
    - port: 443
      proto: tcp
```

## Run it

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs --limit web01 --check
ansible-playbook -i inventory.yml mceikens.baremetalspray.install_server_libs --limit web01
```

Put configuration files below `servers/web01/data/` (for example `data/etc/nginx/conf.d/site.conf`) and transfer them:

```bash
ansible-playbook -i inventory.yml mceikens.baremetalspray.rollout_server_config --limit web01
```

You can also call the playbooks from your own playbook:

```yaml
- ansible.builtin.import_playbook: mceikens.baremetalspray.install_server_libs
```

## Where to go next

- [Repository layout](02-repository-layout.md): all files and how hosts are selected.
- [Library reference](03-libraries-reference.md): every library and its keys.
- [Playbooks](04-playbooks.md): what each playbook does and its options.
- [Configuration rollout](05-configuration-rollout.md): `data/`, deploy methods, commands, crontabs.
- [Provisioning](06-provisioning.md): databases, users and permissions.
- [Troubleshooting](07-troubleshooting.md).
- [Concepts](../concepts/architecture.md): why the collection works the way it does.
