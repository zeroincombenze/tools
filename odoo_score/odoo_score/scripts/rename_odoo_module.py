#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License GPL-3.0-or-later (https://www.gnu.org/licenses/gpl).
"""Rename installed Odoo modules in the database, keeping all their data.

Works with Odoo 10.0 to 20.0 (Python 2.7 and Python 3); it needs only psycopg2,
so run it with the Python of the Odoo venv of the database.

Reads the Odoo configuration file (default /etc/odoo/odoo.conf):

    [options]
    db_name = mydb
    addons_path = /path/a,/path/b

    [steady_migration]
    module_rename = [(old1,new1),(old2,new2)]

For every (old, new) couple:
  a. skip if new is already installed in ir_module_module
  b. skip if old is not in ir_module_module
  c. skip if new is not found in addons_path
  d. rename old -> new: module record, XML-IDs, dependencies, view keys

The script refuses to run while Odoo is running on the database.
All couples run in a single transaction: any error rolls everything back.
After the rename, update the modules: odoo -c <conf> -d <db> -u new1,new2
"""

from __future__ import print_function

import argparse
import errno
import os
import re
import socket
import sys

import psycopg2

try:
    import configparser
except ImportError:  # Python 2.7 (Odoo 10.0)
    import ConfigParser as configparser

__version__ = "2.1.1"

INSTALLED_STATES = ("installed", "to upgrade", "to remove")
MANIFESTS = ("__manifest__.py", "__openerp__.py")
RE_COUPLE = re.compile(
    r"\(\s*['\"]?([A-Za-z0-9_]+)['\"]?\s*,\s*['\"]?([A-Za-z0-9_]+)['\"]?\s*\)"
)


EPILOG = """\
The modules to rename are declared in the Odoo configuration file (-c),
section [steady_migration], parameter module_rename, as a list of
(old_name,new_name) couples:

    [options]
    db_name = mydb
    addons_path = /opt/odoo/addons,/opt/odoo/custom

    [steady_migration]
    module_rename = [(l10n_it_old,l10n_it_new),(my_module,my_module_new)]

Every couple is skipped when the new module is already installed, the old
module is not in the database or the new module is not found in addons_path.
Odoo must be stopped; all couples run in one transaction.

Examples:
    rename_odoo_module -c /etc/odoo/odoo.conf -d mydb -n    # dry run
    rename_odoo_module -c /etc/odoo/odoo.conf -d mydb
    odoo -c /etc/odoo/odoo.conf -d mydb -u l10n_it_new,my_module_new \\
        --stop-after-init
"""


def msg(text, level="INFO"):
    print("%-7s %s" % (level, text))


def cfg_value(cfg, section, keys, default=None):
    """Return the first set value of keys; Odoo writes 'False' for unset values.

    keys may be a list, for options renamed across versions
    (Odoo 10.0 xmlrpc_port -> Odoo 11.0+ http_port).
    """
    if not isinstance(keys, (list, tuple)):
        keys = [keys]
    for key in keys:
        if cfg.has_option(section, key):
            value = cfg.get(section, key).strip()
            if value not in ("", "False", "None"):
                return value
    return default


def read_config(conf_path):
    if not os.path.isfile(conf_path):
        raise SystemExit("Configuration file %s not found" % conf_path)
    cfg = configparser.RawConfigParser()
    cfg.read(conf_path)
    if not cfg.has_section("steady_migration"):
        raise SystemExit("No section [steady_migration] in %s" % conf_path)
    spec = cfg_value(cfg, "steady_migration", "module_rename", "")
    couples = RE_COUPLE.findall(spec)
    if not couples:
        raise SystemExit(
            "No valid module_rename couples in [steady_migration] of %s" % conf_path
        )
    return cfg, couples


def connect(cfg, db_name):
    params = {"dbname": db_name, "application_name": "rename_odoo_module"}
    for key, param in (
        ("db_host", "host"),
        ("db_port", "port"),
        ("db_user", "user"),
        ("db_password", "password"),
        ("db_sslmode", "sslmode"),
    ):
        value = cfg_value(cfg, "options", key)
        if value:
            params[param] = value
    try:
        return psycopg2.connect(**params)
    except psycopg2.OperationalError as e:
        error = str(e).strip()
    # The server message may be localized: ask the maintenance db instead
    server = "%s:%s" % (params.get("host", "localhost"), params.get("port", "5432"))
    for maint_db in ("postgres", "template1"):
        params["dbname"] = maint_db
        try:
            conn = psycopg2.connect(**params)
        except psycopg2.OperationalError:
            continue
        try:
            cr = conn.cursor()
            cr.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            exists = bool(cr.fetchone())
        finally:
            conn.close()
        if not exists:
            raise SystemExit("Database %s does not exist on %s" % (db_name, server))
        break
    raise SystemExit(
        "Cannot connect to database %s on %s: %s" % (db_name, server, error)
    )


def check_http_port(cfg):
    enabled = cfg_value(cfg, "options", ["http_enable", "xmlrpc"], "True")
    if enabled.lower() == "false":
        return False
    host = cfg_value(cfg, "options", ["http_interface", "xmlrpc_interface"])
    if not host or host == "0.0.0.0":
        host = "127.0.0.1"
    port = int(cfg_value(cfg, "options", ["http_port", "xmlrpc_port"], "8069"))
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(1)
        if sock.connect_ex((host, port)) == 0:
            return "Odoo HTTP port %s:%s is open" % (host, port)
    finally:
        sock.close()
    return False


def check_pidfile(cfg):
    pidfile = cfg_value(cfg, "options", "pidfile")
    if not pidfile or not os.path.isfile(pidfile):
        return False
    try:
        with open(pidfile) as fd:
            pid = int(fd.read().strip())
        os.kill(pid, 0)
    except ValueError:
        return False  # unreadable pidfile
    except OSError as e:
        if e.errno == errno.ESRCH:
            return False  # stale pidfile
        if e.errno != errno.EPERM:
            raise
    return "Odoo process of pidfile %s is alive" % pidfile


def check_odoo_stopped(cfg, cr, db_name):
    """Rule 1: abort if Odoo (or any other client) is working on the database."""
    errors = []
    cr.execute(
        "SELECT pid, application_name FROM pg_stat_activity"
        " WHERE datname = %s AND pid <> pg_backend_pid()",
        (db_name,),
    )
    sessions = cr.fetchall()
    if sessions:
        # Odoo 11+ names its sessions odoo-<pid>; Odoo 10.0 leaves the name empty
        errors.append(
            "Clients connected to database %s (sessions %s)"
            % (db_name, ", ".join("%s:%s" % (s[0], s[1] or "?") for s in sessions))
        )
    for error in (check_http_port(cfg), check_pidfile(cfg)):
        if error:
            errors.append(error)
    if errors:
        for error in errors:
            msg(error, "ERROR")
        raise SystemExit("Stop Odoo before running this script")


def find_in_addons_path(cfg, module):
    for path in (cfg_value(cfg, "options", "addons_path", "") or "").split(","):
        path = os.path.expanduser(path.strip())
        if not path:
            continue
        for manifest in MANIFESTS:
            if os.path.isfile(os.path.join(path, module, manifest)):
                return os.path.join(path, module)
    return False


def column_exists(cr, table, column):
    cr.execute(
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_schema = current_schema()"
        " AND table_name = %s AND column_name = %s",
        (table, column),
    )
    return bool(cr.fetchone())


def execute(cr, query, args):
    cr.execute(query, args)
    return cr.rowcount


def module_state(cr, module):
    cr.execute("SELECT id, state FROM ir_module_module WHERE name = %s", (module,))
    return cr.fetchone()


def rename_module(cfg, cr, old, new):
    """Rename one module; return True if renamed, False if skipped."""
    if old == new:
        msg("%s -> %s: same name, skipped" % (old, new), "WARNING")
        return False
    new_row = module_state(cr, new)
    # 3a. new module already installed
    if new_row and new_row[1] in INSTALLED_STATES:
        msg("%s -> %s: %s is already %s, skipped" % (old, new, new, new_row[1]))
        return False
    # 3b. old module not in database
    old_row = module_state(cr, old)
    if not old_row:
        msg("%s -> %s: %s not found in database, skipped" % (old, new, old))
        return False
    # 3c. new module not in addons path
    new_path = find_in_addons_path(cfg, new)
    if not new_path:
        msg("%s -> %s: %s not found in addons_path, skipped" % (old, new, new))
        return False
    cr.execute("SELECT count(*) FROM ir_model_data WHERE module = %s", (new,))
    if cr.fetchone()[0]:
        msg(
            "%s -> %s: XML-IDs of %s already exist (failed install?), skipped"
            % (old, new, new),
            "WARNING",
        )
        return False
    if find_in_addons_path(cfg, old):
        msg(
            "%s still found in addons_path: remove it, or Odoo will list it again"
            % old,
            "WARNING",
        )

    # 3d. rename
    if new_row:
        # Empty record created by "Update Apps List": it blocks the unique name
        execute(
            cr,
            "DELETE FROM ir_model_data WHERE module = 'base'"
            " AND model = 'ir.module.module' AND name = %s",
            ("module_%s" % new,),
        )
        execute(cr, "DELETE FROM ir_module_module WHERE id = %s", (new_row[0],))
        msg("%s: removed not installed record id=%s" % (new, new_row[0]))
    execute(
        cr, "UPDATE ir_module_module SET name = %s WHERE id = %s", (new, old_row[0])
    )
    execute(
        cr,
        "UPDATE ir_model_data SET name = %s WHERE module = 'base'"
        " AND model = 'ir.module.module' AND name = %s",
        ("module_%s" % new, "module_%s" % old),
    )
    xmlids = execute(
        cr, "UPDATE ir_model_data SET module = %s WHERE module = %s", (new, old)
    )
    deps = execute(
        cr,
        "UPDATE ir_module_module_dependency SET name = %s WHERE name = %s",
        (new, old),
    )
    # Odoo 11.0+
    if column_exists(cr, "ir_module_module_exclusion", "name"):
        execute(
            cr,
            "UPDATE ir_module_module_exclusion SET name = %s WHERE name = %s",
            (new, old),
        )
    views = 0
    if column_exists(cr, "ir_ui_view", "key"):
        views = execute(
            cr,
            "UPDATE ir_ui_view SET key = %s || substr(key, %s)"
            " WHERE left(key, %s) = %s",
            (new + ".", len(old) + 2, len(old) + 1, old + "."),
        )
    # Odoo 10.0 - 15.0
    if column_exists(cr, "ir_translation", "module"):
        execute(
            cr, "UPDATE ir_translation SET module = %s WHERE module = %s", (new, old)
        )
    msg(
        "%s -> %s: renamed module id=%s (state %s), %d XML-IDs, %d dependencies,"
        " %d view keys; code from %s"
        % (old, new, old_row[0], old_row[1], xmlids, deps, views, new_path)
    )
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Rename installed Odoo modules keeping their data",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG,
    )
    parser.add_argument(
        "-c", "--config", default="/etc/odoo/odoo.conf", help="Odoo config file (default: %(default)s)"
    )
    parser.add_argument("-d", "--database", help="database (default: db_name)")
    parser.add_argument(
        "-n", "--dry-run", action="store_true", help="show, then roll back"
    )
    parser.add_argument("-V", "--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    cfg, couples = read_config(args.config)
    db_name = args.database or cfg_value(cfg, "options", "db_name")
    if not db_name or "," in db_name:
        raise SystemExit("Give one database with -d (db_name is %r)" % db_name)

    conn = connect(cfg, db_name)
    renamed = []
    try:
        cr = conn.cursor()
        check_odoo_stopped(cfg, cr, db_name)
        if not column_exists(cr, "ir_module_module", "name"):
            raise SystemExit("Database %s is not an Odoo database" % db_name)
        # Nobody else may touch the module list while we work
        cr.execute("LOCK TABLE ir_module_module IN ACCESS EXCLUSIVE MODE NOWAIT")
        for old, new in couples:
            if rename_module(cfg, cr, old, new):
                renamed.append(new)
        cr.close()
        if args.dry_run:
            conn.rollback()
            msg("Dry run: all changes rolled back")
        else:
            conn.commit()
            msg("Changes committed")
    except BaseException:
        conn.rollback()
        msg("Nothing changed: all changes rolled back", "ERROR")
        raise
    finally:
        conn.close()
    if renamed and not args.dry_run:
        msg(
            "Now update the modules (and the modules depending on them):\n"
            "        odoo -c %s -d %s -u %s --stop-after-init"
            % (args.config, db_name, ",".join(renamed))
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
