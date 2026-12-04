#!/usr/bin/python
DOCUMENTATION = r"""
module: db_provision
short_description: Reconcile databases, users and permissions for MariaDB and PostgreSQL
description:
  - Creates missing objects and REMOVES everything that is not in the configuration.
  - Connects locally as root (MariaDB) or as system user postgres, without Python drivers.
options:
  engine: {type: str, required: true, choices: [mariadb, postgres], description: Database system}
  config: {type: dict, required: true, description: Content of the provisioning file}
  env_values: {type: dict, default: {}, description: Values of the referenced environment variables}
author: ["MCEikens - Eike Drost <dialog@mceikens.de>"]
"""

import base64
import hashlib
import hmac
import os
import re

from ansible.module_utils.basic import AnsibleModule

NAME = re.compile(r"^[A-Za-z0-9_$-]{1,63}$")
HOST = re.compile(r"^[A-Za-z0-9_.:%/-]{1,255}$")
WORD = re.compile(r"^[A-Za-z0-9_.@-]+$")

MARIADB_PRIVS = {
    "SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "REFERENCES", "INDEX", "ALTER",
    "CREATE TEMPORARY TABLES", "LOCK TABLES", "EXECUTE", "CREATE VIEW", "SHOW VIEW",
    "CREATE ROUTINE", "ALTER ROUTINE", "EVENT", "TRIGGER",
}
PG_DB = {"CONNECT", "CREATE", "TEMPORARY"}
PG_TABLE = {"SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"}

BEHAVIOR = {
    "remove_databases": True,
    "remove_users": True,
    "revoke_permissions": True,
    "update_passwords": True,
    "protected_databases": [],
    "protected_users": [],
}


def parse_behavior(given):
    given = given or {}
    unknown = set(given) - set(BEHAVIOR)
    if unknown:
        raise ConfigError("behavior: unknown keys: %s" % ", ".join(sorted(unknown)))
    result = dict(BEHAVIOR)
    for key, value in given.items():
        if not isinstance(value, type(BEHAVIOR[key])):
            expected = "a list" if isinstance(BEHAVIOR[key], list) else "true or false"
            raise ConfigError("behavior.%s must be %s" % (key, expected))
        result[key] = value
    return result


class ConfigError(Exception):
    pass


def parse(engine, config, env):
    for key in ("databases", "users", "permissions"):
        if key not in config:
            raise ConfigError("Section '%s' is missing. If it should be empty, specify '%s: {}'." % (key, key))
    unknown = set(config) - {"databases", "users", "permissions", "behavior"}
    if unknown:
        raise ConfigError("Unknown sections: %s" % ", ".join(sorted(unknown)))

    admin = "root" if engine == "mariadb" else "postgres"
    system_dbs = ({"mysql", "information_schema", "performance_schema", "sys"} if engine == "mariadb"
                  else {"postgres", "template0", "template1"})
    system_users = ({"mariadb.sys", "mysql", "debian-sys-maint", "PUBLIC"} if engine == "mariadb" else set())

    databases = {}
    for name, opts in (config["databases"] or {}).items():
        opts = opts or {}
        if not NAME.match(name) or name in system_dbs:
            raise ConfigError("Database name not allowed: %s" % name)
        for key, value in opts.items():
            if key not in ("charset", "collation") or not WORD.match(str(value)):
                raise ConfigError("Database %s: invalid option %s" % (name, key))
        databases[name] = opts

    users, admin_password = {}, None
    for name, opts in (config["users"] or {}).items():
        opts = opts or {}
        is_admin = name in ("root", admin)
        if not NAME.match(name) or name in system_users or name.startswith("pg_"):
            raise ConfigError("Username not allowed: %s" % name)
        source = opts.get("password") or {}
        given = [k for k, v in source.items() if v not in (None, "")]
        if len(given) != 1 or len(source) != 1:
            raise ConfigError("User %s: specify exactly one variant under password" % name)
        kind, value = given[0], str(source[given[0]])
        if kind == "stringData":
            password = value
        elif kind == "base64Data":
            try:
                password = base64.b64decode(value, validate=True).decode("utf-8")
            except Exception:
                raise ConfigError("User %s: base64Data is not valid Base64 (UTF-8)" % name)
        elif kind == "environmentData":
            password = env.get(value)
        elif kind == "secret_store_ref":
            raise ConfigError("User %s: secret_store_ref is not implemented yet" % name)
        else:
            raise ConfigError("User %s: unknown password variant %s" % (name, kind))
        if not password:
            raise ConfigError("User %s: password is empty (is the environment variable set?)" % name)
        host = str(opts.get("host", "localhost"))
        if set(opts) - {"password", "host"} or not HOST.match(host):
            raise ConfigError("User %s: invalid options" % name)
        if is_admin:
            if admin_password is not None or "host" in opts:
                raise ConfigError("Specify the admin user only once and without host")
            admin_password = password
        else:
            users[name] = {"password": password, "host": host}

    grants = {}
    allowed = MARIADB_PRIVS if engine == "mariadb" else PG_DB | PG_TABLE
    for user, dbs in (config["permissions"] or {}).items():
        if user not in users:
            raise ConfigError("permissions: user %s is not listed under users (the admin needs no permissions)" % user)
        for db, entry in (dbs or {}).items():
            if db not in databases:
                raise ConfigError("permissions: database %s is not listed under databases" % db)
            privs = {str(p).strip().upper() for p in (entry or {}).get("permissions") or []}
            privs = {"ALL" if p in ("*", "ALL PRIVILEGES") else p for p in privs}
            if "ALL" in privs:
                privs = {"ALL"}
            elif privs - allowed:
                raise ConfigError("%s/%s: unsupported privileges: %s" % (user, db, ", ".join(sorted(privs - allowed))))
            if privs:
                grants.setdefault(user, {})[db] = privs
    return databases, users, grants, admin_password, system_dbs, system_users


class Base(object):
    def __init__(self, module):
        self.module = module
        self.actions = []

    def run(self, argv, sql):
        rc, out, err = self.module.run_command(argv, data=sql, environ_update={"LC_ALL": "C.UTF-8"})
        if rc != 0:
            self.module.fail_json(msg="SQL failed: %s" % err.strip(), actions=self.actions)
        return [line for line in out.split("\n") if line != ""]

    def change(self, description, sql, db=None):
        self.actions.append(description)
        if not self.module.check_mode:
            self.query(sql, db)


class MariaDB(Base):
    def __init__(self, module):
        super(MariaDB, self).__init__(module)
        self.binary = module.get_bin_path("mariadb") or module.get_bin_path("mysql", required=True)

    def query(self, sql, db=None):
        return self.run([self.binary, "--batch", "--raw", "--skip-column-names", "--user=root"], sql)

    @staticmethod
    def ident(name):
        return "`%s`" % name.replace("`", "``")

    @staticmethod
    def account(user, host):
        return "'%s'@'%s'" % (user, host)

    @staticmethod
    def hashed(password):
        return "*" + hashlib.sha1(hashlib.sha1(password.encode("utf-8")).digest()).hexdigest().upper()

    def db_pattern(self, name):
        return self.ident(name.replace("_", "\\_").replace("%", "\\%"))

    def current_grants(self, account):
        found = set()
        for line in self.query("SHOW GRANTS FOR %s;" % account):
            match = re.match(r"^GRANT (.+?) ON (.+?) TO .+?( WITH GRANT OPTION)?$", line)
            if not match:
                found.add(("role", line.split(" TO ")[0], False))
                continue
            privs, target, grant_option = match.groups()
            privs = re.sub(r" IDENTIFIED .*", "", privs)
            if target == "*.*" and privs == "USAGE" and not grant_option:
                continue
            for priv in privs.split(", "):
                priv = "ALL" if priv == "ALL PRIVILEGES" else priv
                found.add((target, priv, bool(grant_option)))
        return found

    def apply(self, databases, users, grants, admin_password, system_dbs, system_users):
        if "MariaDB" not in self.query("SELECT VERSION();")[0]:
            self.module.fail_json(msg="Only MariaDB is supported, not Oracle MySQL")

        existing = {}
        for row in self.query("SELECT SCHEMA_NAME, DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME "
                              "FROM information_schema.SCHEMATA;"):
            name, charset, collation = row.split("\t")
            existing[name] = (charset, collation)

        for name, opts in databases.items():
            clause = ""
            if "charset" in opts:
                clause += " CHARACTER SET %s" % opts["charset"]
            if "collation" in opts:
                clause += " COLLATE %s" % opts["collation"]
            if name not in existing:
                self.change("Create database: %s" % name, "CREATE DATABASE %s%s;" % (self.ident(name), clause))
            elif (opts.get("charset", existing[name][0]) != existing[name][0]
                  or opts.get("collation", existing[name][1]) != existing[name][1]):
                self.change("Alter database: %s" % name, "ALTER DATABASE %s%s;" % (self.ident(name), clause))

        accounts = {}
        for row in self.query("SELECT User, Host, plugin, authentication_string, Password, is_role FROM mysql.user;"):
            user, host, plugin, auth, password, is_role = (row.split("\t") + [""] * 6)[:6]
            if is_role != "Y":
                accounts[(user, host)] = (plugin, auth or password)

        for (user, host) in sorted(accounts):
            if user == "root" or user in system_users or user in self.behavior["protected_users"]:
                continue
            if not self.behavior["remove_users"]:
                continue
            if user not in users or users[user]["host"] != host:
                quoted = "'%s'@'%s'" % (user.replace("\\", "\\\\").replace("'", "''"),
                                        host.replace("\\", "\\\\").replace("'", "''"))
                self.change("REMOVE user: %s@%s" % (user, host), "DROP USER %s;" % quoted)
        for name in sorted(existing):
            if (self.behavior["remove_databases"] and name not in databases and name not in system_dbs
                    and name not in self.behavior["protected_databases"] and name != "lost+found"):
                self.change("REMOVE database: %s" % name, "DROP DATABASE %s;" % self.ident(name))

        for name, spec in users.items():
            account = self.account(name, spec["host"])
            digest = self.hashed(spec["password"])
            current = accounts.get((name, spec["host"]))
            if current is None:
                self.change("Create user: %s@%s" % (name, spec["host"]),
                            "CREATE USER %s IDENTIFIED BY PASSWORD '%s';" % (account, digest))
            elif self.behavior["update_passwords"] and current != ("mysql_native_password", digest):
                self.change("Change password: %s@%s" % (name, spec["host"]),
                            "ALTER USER %s IDENTIFIED BY PASSWORD '%s';" % (account, digest))

            wanted = set()
            for db, privs in grants.get(name, {}).items():
                wanted |= {(self.db_pattern(db) + ".*", p, False) for p in privs}
            have = self.current_grants(account) if current is not None else set()
            strict = self.behavior["revoke_permissions"]
            missing = {g for g in wanted if g not in have and (g[0], "ALL", False) not in have
                       and (g[0], "ALL", True) not in have and (g[0], g[1], True) not in have}
            if (have != wanted) if strict else missing:
                sql = "REVOKE ALL PRIVILEGES, GRANT OPTION FROM %s;" % account if strict else ""
                for db, privs in grants.get(name, {}).items():
                    what = "ALL PRIVILEGES" if "ALL" in privs else ", ".join(sorted(privs))
                    sql += "GRANT %s ON %s.* TO %s;" % (what, self.db_pattern(db), account)
                self.change("Set permissions: %s@%s" % (name, spec["host"]), sql)

        if admin_password and self.behavior["update_passwords"]:
            digest = self.hashed(admin_password)
            shown = "\n".join(self.query("SHOW CREATE USER 'root'@'localhost';"))
            if digest not in shown:
                self.change("Change password: root@localhost",
                            "ALTER USER 'root'@'localhost' IDENTIFIED VIA unix_socket "
                            "OR mysql_native_password USING '%s';" % digest)


def scram(password, salt=None, iterations=4096):
    salt = salt or os.urandom(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    client = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    server = hmac.new(salted, b"Server Key", hashlib.sha256).digest()

    def b64(raw):
        return base64.b64encode(raw).decode("ascii")

    return "SCRAM-SHA-256$%d:%s$%s:%s" % (iterations, b64(salt), b64(hashlib.sha256(client).digest()), b64(server))


def scram_matches(password, stored):
    match = re.match(r"^SCRAM-SHA-256\$(\d+):([^$]+)\$", stored or "")
    if not match:
        return False
    return scram(password, base64.b64decode(match.group(2)), int(match.group(1))) == stored


class Postgres(Base):
    def query(self, sql, db=None):
        runuser = self.module.get_bin_path("runuser", required=True)
        return self.run([runuser, "-u", "postgres", "--", "psql", "-X", "-q", "-t", "-A", "-F", "\t",
                         "-v", "ON_ERROR_STOP=1", "-d", db or "postgres"], sql)

    @staticmethod
    def ident(name):
        return '"%s"' % name.replace('"', '""')

    @staticmethod
    def literal(value):
        return "'%s'" % value.replace("'", "''")

    @staticmethod
    def expand(privs):
        if not privs:
            return set(), set(), set(), set()
        if "ALL" in privs:
            return set(PG_DB), {"USAGE", "CREATE"}, set(PG_TABLE), {"USAGE", "SELECT", "UPDATE"}
        database = (privs & PG_DB) | {"CONNECT"}
        schema = {"USAGE"} | (privs & {"CREATE"})
        sequences = set()
        if "SELECT" in privs:
            sequences.add("SELECT")
        if privs & {"INSERT", "UPDATE"}:
            sequences.add("USAGE")
        return database, schema, privs & PG_TABLE, sequences

    def rights_differ(self, user, db, privs):
        database, schema, tables, sequences = self.expand(privs)
        strict = self.behavior["revoke_permissions"]

        def differs(have, wanted):
            return have != wanted if strict else not wanted <= have

        role = "(SELECT oid FROM pg_roles WHERE rolname = %s)" % self.literal(user)

        def acl(column):
            return ("(SELECT coalesce(string_agg(a.privilege_type, ','), '') FROM aclexplode(%s) a "
                    "WHERE a.grantee = %s)" % (column, role))

        have_db = self.query("SELECT %s FROM pg_database WHERE datname = %s;" % (acl("datacl"), self.literal(db)))
        have_schema = self.query("SELECT %s FROM pg_namespace WHERE nspname = 'public';" % acl("nspacl"), db)

        def as_set(rows):
            return set(rows[0].split(",")) if rows and rows[0] else set()

        if differs(as_set(have_db), database) or differs(as_set(have_schema), schema):
            return True
        for row in self.query(
                "SELECT c.relkind, %s FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m','f','S') "
                "AND c.relowner <> coalesce(%s, 0);" % (acl("c.relacl"), role), db):
            kind, have = row.split("\t")
            if differs(as_set([have]), sequences if kind == "S" else tables):
                return True
        defaults = {"r": set(), "S": set()}
        for row in self.query(
                "SELECT d.defaclobjtype, a.privilege_type FROM pg_default_acl d, aclexplode(d.defaclacl) a "
                "WHERE a.grantee = %s;" % role, db):
            kind, priv = row.split("\t")
            defaults.setdefault(kind, set()).add(priv)
        return differs(defaults["r"], tables) or differs(defaults["S"], sequences)

    def set_rights(self, user, db, privs):
        database, schema, tables, sequences = self.expand(privs)
        u, d = self.ident(user), self.ident(db)
        strict = self.behavior["revoke_permissions"]
        self.change("Set permissions: %s on %s" % (user, db),
                    ("REVOKE ALL ON DATABASE %s FROM %s;" % (d, u) if strict else "")
                    + ("GRANT %s ON DATABASE %s TO %s;" % (", ".join(sorted(database)), d, u) if database else ""))
        sql = "BEGIN;"
        for kind in ("TABLES", "SEQUENCES") if strict else ():
            sql += "REVOKE ALL ON ALL %s IN SCHEMA public FROM %s;" % (kind, u)
            sql += "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON %s FROM %s;" % (kind, u)
        if strict:
            sql += "REVOKE ALL ON SCHEMA public FROM %s;" % u
        if schema:
            sql += "GRANT %s ON SCHEMA public TO %s;" % (", ".join(sorted(schema)), u)
        for kind, wanted in (("TABLES", tables), ("SEQUENCES", sequences)):
            if wanted:
                names = ", ".join(sorted(wanted))
                sql += "GRANT %s ON ALL %s IN SCHEMA public TO %s;" % (names, kind, u)
                sql += "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT %s ON %s TO %s;" % (names, kind, u)
        if not self.module.check_mode:
            self.query(sql + "COMMIT;", db)

    def apply(self, databases, users, grants, admin_password, system_dbs, system_users):
        existing = {}
        for row in self.query("SELECT datname, pg_encoding_to_char(encoding), datcollate FROM pg_database;"):
            name, encoding, collate = row.split("\t")
            existing[name] = {"charset": encoding, "collation": collate}
        for name, opts in databases.items():
            for key, value in opts.items():
                if name in existing and str(value).lower() != existing[name][key].lower():
                    self.module.fail_json(msg="Database %s: %s cannot be changed in PostgreSQL" % (name, key))

        roles = {}
        for row in self.query(
                "SELECT rolname, coalesce(rolpassword, ''), "
                "(rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls) "
                "FROM pg_authid WHERE rolcanlogin AND rolname <> 'postgres' AND rolname !~ '^pg_';"):
            name, password, elevated = row.split("\t")
            roles[name] = (password, elevated == "t")

        strict = self.behavior["revoke_permissions"]
        drop_dbs = sorted(set(existing) - set(databases) - system_dbs - set(self.behavior["protected_databases"]))
        if not self.behavior["remove_databases"]:
            drop_dbs = []
        for name in drop_dbs:
            self.change("REMOVE database: %s" % name, "DROP DATABASE %s WITH (FORCE);" % self.ident(name))
        remaining = sorted((set(existing) - set(drop_dbs)) - {"template0", "template1"})
        drop_roles = sorted(set(roles) - set(users) - set(self.behavior["protected_users"]))
        for name in drop_roles if self.behavior["remove_users"] else []:
            role = self.ident(name)
            self.actions.append("REMOVE user: %s (owned objects are reassigned to postgres)" % name)
            if not self.module.check_mode:
                for db in remaining:
                    self.query("REASSIGN OWNED BY %s TO postgres; DROP OWNED BY %s;" % (role, role), db)
                self.query("DROP ROLE %s;" % role)

        for name, opts in databases.items():
            if name not in existing:
                sql = "CREATE DATABASE %s TEMPLATE template0" % self.ident(name)
                if "charset" in opts:
                    sql += " ENCODING %s" % self.literal(str(opts["charset"]))
                if "collation" in opts:
                    sql += " LC_COLLATE %s LC_CTYPE %s" % ((self.literal(str(opts["collation"])),) * 2)
                self.change("Create database: %s" % name, sql + ";")

        for name, spec in users.items():
            if name not in roles:
                self.change("Create user: %s" % name,
                            "CREATE ROLE %s LOGIN PASSWORD %s;" % (self.ident(name), self.literal(scram(spec["password"]))))
                continue
            if self.behavior["update_passwords"] and not scram_matches(spec["password"], roles[name][0]):
                self.change("Change password: %s" % name,
                            "ALTER ROLE %s PASSWORD %s;" % (self.ident(name), self.literal(scram(spec["password"]))))
            if strict and roles[name][1]:
                self.change("Revoke elevated attributes: %s" % name,
                            "ALTER ROLE %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;" % self.ident(name))

        for row in self.query("SELECT r.rolname, m.rolname FROM pg_auth_members a "
                              "JOIN pg_roles r ON r.oid = a.roleid JOIN pg_roles m ON m.oid = a.member;"):
            group, member = row.split("\t")
            if strict and member in users:
                self.change("Remove role membership: %s from %s" % (member, group),
                            "REVOKE %s FROM %s;" % (self.ident(group), self.ident(member)))

        for db in databases:
            if self.module.check_mode and db not in existing:
                continue
            public = self.query("SELECT count(*) FROM pg_database d, aclexplode(coalesce(d.datacl, "
                                "acldefault('d', d.datdba))) a WHERE d.datname = %s AND a.grantee = 0;" % self.literal(db))
            if strict and public[0] != "0":
                self.change("Revoke PUBLIC privileges: %s" % db, "REVOKE ALL ON DATABASE %s FROM PUBLIC;" % self.ident(db))
            for user in users:
                if self.module.check_mode and user not in roles:
                    if grants.get(user, {}).get(db):
                        self.actions.append("Set permissions: %s on %s" % (user, db))
                    continue
                privs = grants.get(user, {}).get(db, set())
                if self.rights_differ(user, db, privs):
                    self.set_rights(user, db, privs)

        if admin_password and self.behavior["update_passwords"]:
            stored = self.query("SELECT coalesce(rolpassword, '') FROM pg_authid WHERE rolname = 'postgres';")
            if not scram_matches(admin_password, stored[0] if stored else ""):
                self.change("Change password: postgres",
                            "ALTER ROLE postgres PASSWORD %s;" % self.literal(scram(admin_password)))


def main():
    module = AnsibleModule(
        argument_spec=dict(
            engine=dict(type="str", required=True, choices=["mariadb", "postgres"]),
            config=dict(type="dict", required=True),
            env_values=dict(type="dict", default={}),
        ),
        supports_check_mode=True,
    )
    try:
        parsed = parse(module.params["engine"], module.params["config"] or {}, module.params["env_values"])
        behavior = parse_behavior((module.params["config"] or {}).get("behavior"))
    except ConfigError as error:
        module.fail_json(msg=str(error))
    except (AttributeError, TypeError):
        module.fail_json(msg="Configuration has an invalid structure")
    server = (MariaDB if module.params["engine"] == "mariadb" else Postgres)(module)
    server.behavior = behavior
    server.apply(*parsed)
    module.exit_json(changed=bool(server.actions), actions=server.actions)


if __name__ == "__main__":
    main()
