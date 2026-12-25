Rename modules keeping their data
---------------------------------

**rename_odoo_module** renames installed Odoo modules (Odoo 10.0 to 20.0) directly
in the database, keeping all their data: module record, XML-IDs, dependencies
and view keys. Use it when a module must change name, e.g. to avoid a conflict
with an OCA module name. Odoo must be stopped.

Declare the couples in the Odoo configuration file:

::

    [steady_migration]
    module_rename = [(old1,new1),(old2,new2)]

A couple is skipped when the new module is already installed, the old module is
not in the database or the new module is not found in addons_path.

::

    rename_odoo_module -c /etc/odoo/odoo.conf -d DB -n    # dry run
    rename_odoo_module -c /etc/odoo/odoo.conf -d DB
    odoo -c /etc/odoo/odoo.conf -d DB -u new1,new2 --stop-after-init

When the package is not installed in the Odoo venv of the database, run the
script file with that venv's Python
(``<venv>/bin/python <path>/odoo_score/scripts/rename_odoo_module.py``).
