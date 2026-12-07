#!/usr/bin/python
# -*- coding: utf-8 -*-

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: kv_provision
short_description: Reconcile ACL users of Redis, Valkey and DragonflyDB
description:
  - Reads the desired users and permissions and reconciles them against a running server using the ACL commands.
  - Talks RESP directly over TCP or a unix socket, no client binary is required.
  - The user C(default) is the administrator. It is never deleted.
options:
  engine:
    description: Server flavour.
    type: str
    required: true
    choices: [redis, valkey, dragonflydb]
  config:
    description: Content of the provisioning file.
    type: dict
    required: true
  env_values:
    description: Values of environment variables read on the controller, keyed by name.
    type: dict
    default: {}
  host:
    type: str
    default: 127.0.0.1
  port:
    type: int
    default: 6379
  socket:
    description: Path of a unix socket. Takes precedence over host and port.
    type: path
  timeout:
    type: float
    default: 10
author:
  - MCEikens - Eike Drost (@mceikens)
"""

import base64
import hashlib
import re
import socket as socketlib

from ansible.module_utils.basic import AnsibleModule

PROBE_USER = "baremetalspray_probe"
USER_RE = re.compile(r"^[A-Za-z0-9_.@-]+$")
USER_KEYS = {"password", "nopass", "enabled", "permissions"}
PERMISSION_KEYS = {"keys", "readKeys", "writeKeys", "channels", "commands"}
PASSWORD_KEYS = {"stringData", "base64Data", "environmentData"}
BEHAVIOR_DEFAULTS = {
    "remove_users": True,
    "update_passwords": True,
    "protected_users": [],
}


class RespError(Exception):
    pass


class Client(object):
    def __init__(self, host, port, path, timeout):
        if path:
            self.sock = socketlib.socket(socketlib.AF_UNIX, socketlib.SOCK_STREAM)
            self.sock.settimeout(timeout)
            self.sock.connect(path)
        else:
            self.sock = socketlib.create_connection((host, port), timeout)
        self.buf = b""

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _line(self):
        while b"\r\n" not in self.buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RespError("connection closed by server")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\r\n", 1)
        return line

    def _bytes(self, size):
        while len(self.buf) < size + 2:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RespError("connection closed by server")
            self.buf += chunk
        data, self.buf = self.buf[:size], self.buf[size + 2:]
        return data

    def _read(self):
        line = self._line()
        kind, rest = line[:1], line[1:]
        if kind == b"+":
            return rest.decode()
        if kind == b"-":
            raise RespError(rest.decode())
        if kind == b":":
            return int(rest)
        if kind == b"$":
            size = int(rest)
            return None if size < 0 else self._bytes(size).decode()
        if kind == b"*":
            size = int(rest)
            return None if size < 0 else [self._read() for _ in range(size)]
        raise RespError("unexpected reply: %r" % line)

    def call(self, *args):
        out = [b"*" + str(len(args)).encode() + b"\r\n"]
        for arg in args:
            data = arg if isinstance(arg, bytes) else str(arg).encode()
            out.append(b"$" + str(len(data)).encode() + b"\r\n" + data + b"\r\n")
        self.sock.sendall(b"".join(out))
        return self._read()


def resolve_password(name, user, env_values):
    spec = user.get("password")
    if user.get("nopass"):
        if spec:
            raise ValueError("user %s: 'nopass' and 'password' are mutually exclusive" % name)
        return None
    if not isinstance(spec, dict):
        raise ValueError("user %s: 'password' is required (or set 'nopass: true')" % name)
    given = [key for key in spec if spec[key] not in (None, "")]
    unknown = set(spec) - PASSWORD_KEYS - {"secret_store_ref"}
    if unknown or len(given) != 1:
        raise ValueError("user %s: exactly one of stringData, base64Data, environmentData is required" % name)
    key = given[0]
    if key == "secret_store_ref":
        raise ValueError("user %s: secret_store_ref is not implemented" % name)
    if key == "stringData":
        return str(spec[key])
    if key == "base64Data":
        try:
            return base64.b64decode(str(spec[key]), validate=True).decode()
        except Exception:
            raise ValueError("user %s: base64Data is not valid base64" % name)
    var = str(spec[key])
    value = env_values.get(var)
    if value is None or value == "":
        raise ValueError("user %s: environment variable %s is not set on the Ansible controller" % (name, var))
    return value


def as_list(value, label):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    raise ValueError("%s must be a string or a list of strings" % label)


def build_rules(engine, name, user, password, with_password):
    if name == "default" and "permissions" not in user:
        permissions = {"keys": ["*"], "channels": ["*"], "commands": ["+@all"]}
    else:
        permissions = user.get("permissions") or {}
    unknown = set(permissions) - PERMISSION_KEYS
    if unknown:
        raise ValueError("user %s: unknown permission keys: %s" % (name, ", ".join(sorted(unknown))))
    rules = ["on" if user.get("enabled", True) else "off"]
    if with_password:
        if password is None:
            rules.append("nopass")
        else:
            if engine != "dragonflydb":
                rules.append("resetpass")
            rules.append(">" + password)
    rules.append("resetkeys")
    for prefix, key in (("~", "keys"), ("%R~", "readKeys"), ("%W~", "writeKeys")):
        for pattern in as_list(permissions.get(key), "user %s: %s" % (name, key)):
            if re.search(r"\s", pattern):
                raise ValueError("user %s: key pattern %r contains whitespace" % (name, pattern))
            rules.append(prefix + pattern)
    rules.append("resetchannels")
    for pattern in as_list(permissions.get("channels"), "user %s: channels" % name):
        if re.search(r"\s", pattern):
            raise ValueError("user %s: channel pattern %r contains whitespace" % (name, pattern))
        rules.append("&" + pattern)
    rules.append("-@all")
    commands = permissions.get("commands")
    if commands is None:
        commands = ["+@all"]
    for entry in as_list(commands, "user %s: commands" % name):
        rules.extend(entry.split())
    return rules


def parse_acl_list(lines):
    users = {}
    for line in lines or []:
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "user":
            users[parts[1]] = parts[2:]
    return users


def strip_passwords(tokens):
    return [t for t in tokens if not (t.startswith("#") or t.startswith(">") or t in ("nopass", "resetpass"))]


def connect(params, admin_password):
    attempts = []
    if admin_password:
        attempts.append(admin_password)
    attempts.append(None)
    last = "no attempt"
    for secret in attempts:
        client = None
        try:
            client = Client(params["host"], params["port"], params["socket"], params["timeout"])
            if secret is not None:
                client.call("AUTH", secret)
            client.call("PING")
            return client
        except RespError as exc:
            last = str(exc)
            if client:
                client.close()
        except (OSError, ValueError) as exc:
            raise RespError("cannot connect: %s" % exc)
    raise RespError("cannot authenticate as the default user: %s" % last)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            engine=dict(type="str", required=True, choices=["redis", "valkey", "dragonflydb"]),
            config=dict(type="dict", required=True),
            env_values=dict(type="dict", default={}, no_log=True),
            host=dict(type="str", default="127.0.0.1"),
            port=dict(type="int", default=6379),
            socket=dict(type="path"),
            timeout=dict(type="float", default=10.0),
        ),
        supports_check_mode=True,
    )
    engine = module.params["engine"]
    config = module.params["config"]
    env_values = module.params["env_values"]

    try:
        unknown_top = set(config) - {"users", "behavior"}
        if unknown_top:
            raise ValueError("unknown top-level keys: %s" % ", ".join(sorted(unknown_top)))
        if not isinstance(config.get("users"), dict):
            raise ValueError("'users' is required (use an empty mapping for none)")
        behavior = dict(BEHAVIOR_DEFAULTS)
        raw_behavior = config.get("behavior") or {}
        unknown_behavior = set(raw_behavior) - set(BEHAVIOR_DEFAULTS)
        if unknown_behavior:
            raise ValueError("unknown behavior keys: %s" % ", ".join(sorted(unknown_behavior)))
        behavior.update(raw_behavior)
        protected = set(as_list(behavior["protected_users"], "behavior.protected_users")) | {"default"}

        desired = {}
        for name, user in config["users"].items():
            name = str(name)
            user = user or {}
            if not USER_RE.match(name) or name == PROBE_USER:
                raise ValueError("invalid user name %r" % name)
            unknown = set(user) - USER_KEYS
            if unknown:
                raise ValueError("user %s: unknown keys: %s" % (name, ", ".join(sorted(unknown))))
            if name == "default" and "enabled" in user and not user["enabled"]:
                raise ValueError("the default user is the administrator and cannot be disabled")
            desired[name] = (user, resolve_password(name, user, env_values))
    except ValueError as exc:
        module.fail_json(msg=str(exc))

    admin_password = desired["default"][1] if "default" in desired else None
    try:
        client = connect(module.params, admin_password)
    except RespError as exc:
        module.fail_json(msg=str(exc))

    actions = []
    try:
        current = parse_acl_list(client.call("ACL", "LIST"))

        def probe(rules):
            client.call("ACL", "SETUSER", PROBE_USER, *rules)
            try:
                return parse_acl_list(client.call("ACL", "LIST")).get(PROBE_USER, [])
            finally:
                client.call("ACL", "DELUSER", PROBE_USER)

        order = [n for n in desired if n != "default"] + (["default"] if "default" in desired else [])
        pending = []
        for name in order:
            user, password = desired[name]
            exists = name in current
            keep_password = exists and not behavior["update_passwords"]
            rules = build_rules(engine, name, user, password, with_password=not keep_password)
            if not exists:
                actions.append("create user %s" % name)
                pending.append((name, rules))
                continue
            wanted = probe(rules)
            have = current[name]
            if keep_password:
                wanted, have = strip_passwords(wanted), strip_passwords(have)
            if wanted != have:
                actions.append("update user %s" % name)
                pending.append((name, rules))

        if behavior["remove_users"]:
            for name in sorted(set(current) - set(desired) - protected):
                actions.append("delete user %s" % name)
                pending.append((name, None))

        if actions and not module.check_mode:
            for name, rules in pending:
                if rules is None:
                    client.call("ACL", "DELUSER", name)
                else:
                    client.call("ACL", "SETUSER", name, *rules)
            try:
                client.call("ACL", "SAVE")
            except RespError as exc:
                module.fail_json(
                    msg="users were applied in memory but could not be saved: %s. "
                        "Configure an ACL file on the server (aclfile)" % exc,
                    actions=actions,
                )
    except (RespError, ValueError, OSError) as exc:
        module.fail_json(msg=str(exc), actions=actions)
    finally:
        client.close()

    module.exit_json(changed=bool(actions), actions=actions)


if __name__ == "__main__":
    main()
